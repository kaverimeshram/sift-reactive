// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Test, Vm} from "forge-std/Test.sol";
import {stdJson} from "forge-std/StdJson.sol";
import {IReactive} from "@reactive/interfaces/IReactive.sol";
import {ISystemContract} from "@reactive/interfaces/ISystemContract.sol";
import {IMorpho, MarketParams} from "../src/IMorpho.sol";
import {TestToken} from "../src/TestToken.sol";
import {FixedPriceOracle} from "../src/FixedPriceOracle.sol";
import {PushOracle} from "../src/PushOracle.sol";
import {SiftVault} from "../src/SiftVault.sol";
import {SiftReactive} from "../src/SiftReactive.sol";

interface IUniV3Factory { function createPool(address, address, uint24) external returns (address); }
interface IUniV3Pool { function initialize(uint160) external; function token0() external view returns (address); }
interface INPM {
    struct MintParams { address token0; address token1; uint24 fee; int24 tickLower; int24 tickUpper; uint256 amount0Desired; uint256 amount1Desired; uint256 amount0Min; uint256 amount1Min; address recipient; uint256 deadline; }
    function mint(MintParams calldata) external payable returns (uint256, uint128, uint256, uint256);
}
interface IRouter02 {
    struct ExactInputSingleParams { address tokenIn; address tokenOut; uint24 fee; address recipient; uint256 amountIn; uint256 amountOutMinimum; uint160 sqrtPriceLimitX96; }
    function exactInputSingle(ExactInputSingleParams calldata) external payable returns (uint256);
}

contract SystemRecorder {
    ISystemContract.CallbackConfiguration_V_1_0[] internal requests;
    function subscribe(uint256, address, uint256, uint256, uint256, uint256) external {}
    function requestCallbackV_1_0(ISystemContract.CallbackConfiguration_V_1_0 memory c) external { requests.push(c); }
    function requestCount() external view returns (uint256) { return requests.length; }
    function request(uint256 i) external view returns (ISystemContract.CallbackConfiguration_V_1_0 memory) { return requests[i]; }
}

contract SiftTest is Test {
    using stdJson for string;

    IMorpho constant MORPHO = IMorpho(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb);
    address constant IRM = 0x46415998764C29aB2a25CbeA6254146D50D22687;
    address constant CALLBACK_PROXY = 0x476F44b11F5C942c58f4c8E3d0300E5710743585;
    address constant SYSTEM = 0x8888888888888888888888888888888888888888;
    IUniV3Factory constant V3 = IUniV3Factory(0x4752ba5DBc23f44D87826276BF6Fd6b1C372aD24);
    INPM constant NPM = INPM(0x27F971cb582BF9E50F397e4d29a5C7A34f11faA2);
    IRouter02 constant ROUTER = IRouter02(0x94cC0AaC535CCDB3C01d6787D6413C739ae12bc4);
    uint256 constant CHAIN = 84532;

    TestToken usd;
    TestToken[3] coll;
    address[3] oracles;
    address[3] pools;
    MarketParams[] params;
    SiftVault vault;
    SiftReactive rx;
    SystemRecorder sys;
    uint256 delivered;
    int256 threshold;

    function _weights() internal view returns (int256[32] memory w1, int256[8] memory b1, int256[8] memory w2, int256 b2, int256 thr) {
        string memory j = vm.readFile("model/weights.json");
        for (uint256 h; h < 8; ++h) {
            for (uint256 i; i < 4; ++i) w1[h * 4 + i] = j.readInt(string.concat(".W1[", vm.toString(h), "][", vm.toString(i), "]"));
            b1[h] = j.readInt(string.concat(".B1[", vm.toString(h), "]"));
            w2[h] = j.readInt(string.concat(".W2[", vm.toString(h), "]"));
        }
        b2 = j.readInt(".B2");
        thr = j.readInt(".threshold");
    }

    function setUp() public {
        vm.createSelectFork("base_sepolia");
        usd = new TestToken("Test USD", "tUSD");
        vm.etch(SYSTEM, address(new SystemRecorder()).code);
        sys = SystemRecorder(SYSTEM);

        SiftReactive.MarketCfg[] memory cfgs = new SiftReactive.MarketCfg[](3);
        for (uint256 m; m < 3; ++m) {
            coll[m] = new TestToken(string.concat("Collateral ", vm.toString(m)), "tCOL");
            // markets 0 and 1 have live oracles; market 2 has a hardcoded $1 oracle, the zombie pattern
            oracles[m] = m < 2 ? address(new PushOracle(1e36)) : address(new FixedPriceOracle(1e36));
            params.push(MarketParams(address(usd), address(coll[m]), oracles[m], IRM, 0.86e18));
            MORPHO.createMarket(params[m]);
            pools[m] = V3.createPool(address(usd), address(coll[m]), 3000);
            IUniV3Pool(pools[m]).initialize(uint160(1 << 96));
            bool c0 = IUniV3Pool(pools[m]).token0() == address(coll[m]);
            usd.mint(address(this), 50_000e18);
            coll[m].mint(address(this), 50_000e18);
            usd.approve(address(NPM), type(uint256).max);
            coll[m].approve(address(NPM), type(uint256).max);
            (address t0, address t1) = c0 ? (address(coll[m]), address(usd)) : (address(usd), address(coll[m]));
            NPM.mint(INPM.MintParams(t0, t1, 3000, -887220, 887220, 50_000e18, 50_000e18, 0, 0, address(this), block.timestamp));
            cfgs[m] = SiftReactive.MarketCfg(keccak256(abi.encode(params[m])), oracles[m], m < 2, 1e36, pools[m], c0, 8600);
        }
        (int256[32] memory w1, int256[8] memory b1, int256[8] memory w2, int256 b2, int256 thr) = _weights();
        threshold = thr;
        address rxAddr = vm.computeCreateAddress(address(this), vm.getNonce(address(this)) + 1);
        vault = new SiftVault(MORPHO, params, CALLBACK_PROXY, rxAddr);
        // Exit at -2.5e8, an earlier operating point than the F1 threshold: on the real data it catches 97% of
        // trap days at 78% precision. A false exit costs a little yield; a missed exit costs principal.
        rx = new SiftReactive(CHAIN, address(MORPHO), address(vault), cfgs, w1, b1, w2, b2, -250_000_000, 100_000_000, 1 days);
        assertEq(address(rx), rxAddr);
        vm.recordLogs();
    }

    function _deliver() internal {
        Vm.Log[] memory logs = vm.getRecordedLogs();
        for (uint256 i; i < logs.length; ++i) {
            Vm.Log memory l = logs[i];
            uint256[4] memory t;
            for (uint256 k; k < l.topics.length; ++k) t[k] = uint256(l.topics[k]);
            vm.prank(SYSTEM);
            rx.react(IReactive.LogRecord(CHAIN, l.emitter, t[0], t[1], t[2], t[3], l.data, block.number, l.topics.length, 0, 0, i));
        }
        vm.recordLogs();
    }

    function _runCallbacks() internal {
        uint256 n = sys.requestCount();
        for (; delivered < n; ++delivered) {
            ISystemContract.CallbackConfiguration_V_1_0 memory c = sys.request(delivered);
            bytes memory payload = c.payload;
            address sender = address(rx);
            assembly { mstore(add(payload, 36), sender) }
            vm.prank(CALLBACK_PROXY);
            (bool ok, bytes memory ret) = c.recipient.call{gas: c.gasLimit}(payload);
            assertTrue(ok, string(ret));
        }
        _deliver();
    }

    function _otherLenders() internal {
        address l = makeAddr("lenders");
        usd.mint(l, 300_000e18);
        vm.startPrank(l);
        usd.approve(address(MORPHO), type(uint256).max);
        for (uint256 m; m < 3; ++m) MORPHO.supply(params[m], 100_000e18, 0, l, "");
        vm.stopPrank();
    }

    function _borrow(uint256 m, uint256 amt, string memory who) internal {
        address b = makeAddr(who);
        coll[m].mint(b, amt * 3);
        vm.startPrank(b);
        coll[m].approve(address(MORPHO), type(uint256).max);
        MORPHO.supplyCollateral(params[m], amt * 3, b, "");
        MORPHO.borrow(params[m], amt, 0, b, b);
        vm.stopPrank();
    }

    function _dump(uint256 m, uint256 amt) internal {
        address d = makeAddr("dumper");
        coll[m].mint(d, amt);
        vm.startPrank(d);
        coll[m].approve(address(ROUTER), amt);
        ROUTER.exactInputSingle(IRouter02.ExactInputSingleParams(address(coll[m]), address(usd), 3000, d, amt, 0, 0));
        vm.stopPrank();
    }

    /// A day passes with ordinary trading, so utilization change is measured over a real window.
    function _settle() internal {
        _deliver();
        delivered = sys.requestCount(); // setup-phase scoring (empty markets filling up) is not under test
        vm.warp(block.timestamp + 1 days + 1);
        _dump(0, 100e18); _dump(1, 100e18); _dump(2, 100e18);
        _deliver();
        vm.warp(block.timestamp + 1 days + 1);
        _dump(0, 100e18); _dump(1, 100e18); _dump(2, 100e18);
        _deliver();
    }

    /// The on-chain model must reproduce the Python reference outputs exactly.
    function test_onchainInferenceMatchesTrainingCode() public view {
        string memory j = vm.readFile("model/vectors.json");
        for (uint256 v; v < 5; ++v) {
            string memory p = string.concat(".vectors[", vm.toString(v), "]");
            int256[4] memory x;
            for (uint256 i; i < 4; ++i) x[i] = j.readInt(string.concat(p, ".features[", vm.toString(i), "]"));
            assertEq(rx.infer(x), j.readInt(string.concat(p, ".out")), "inference parity");
        }
    }

    /// Calm markets: no money moves.
    function test_calmMarketsDoNotMove() public {
        _otherLenders();
        usd.mint(address(this), 30_000e18);
        usd.approve(address(vault), type(uint256).max);
        vault.deposit(30_000e18);
        for (uint256 m; m < 3; ++m) _borrow(m, 40_000e18, string.concat("b", vm.toString(m)));
        _settle();
        assertEq(sys.requestCount(), delivered, "no moves while every market scores safe");
    }

    /// Resolv replay: market 2's collateral breaks while its oracle keeps saying $1 and borrowers start
    /// draining it. The model flags it and the vault's money leaves for the safest market.
    function test_trapMarketIsEmptiedIntoSafestMarket() public {
        _otherLenders();
        usd.mint(address(this), 30_000e18);
        usd.approve(address(vault), type(uint256).max);
        vault.deposit(30_000e18);
        for (uint256 m; m < 3; ++m) _borrow(m, 40_000e18, string.concat("b", vm.toString(m)));
        _settle();
        uint256 before2 = vault.supplied(2);
        assertGt(before2, 9_000e18);

        _dump(2, 200_000e18); // collateral of market 2 trades for cents, oracle still $1
        _deliver();
        _runCallbacks();
        assertGt(vault.supplied(2), before2 - 1, "an oracle gap alone, with idle cash, does not move money");

        _borrow(2, 60_100e18, "drainer"); // borrowers start draining it against the mispriced collateral
        _deliver();
        _runCallbacks();

        int256[4] memory x = rx.features(2);
        assertGt(x[2], 10_000, "oracle premium seen on-chain");
        assertLt(vault.supplied(2), before2 / 10, "vault left the trap market");
        assertGt(vault.supplied(0) + vault.supplied(1), 29_000e18, "money now in the safe markets");
    }

    /// Chaos Labs' point, inverted: high utilization with an honest oracle is demand, not a trap.
    function test_honestHighUtilizationIsNotATrap() public {
        _otherLenders();
        usd.mint(address(this), 30_000e18);
        usd.approve(address(vault), type(uint256).max);
        vault.deposit(30_000e18);
        for (uint256 m; m < 3; ++m) _borrow(m, 40_000e18, string.concat("b", vm.toString(m)));
        _settle();
        uint256 before0 = vault.supplied(0);
        _borrow(0, 60_100e18, "busy"); // market 0 to 91%, collateral price and oracle agree
        _deliver();
        _runCallbacks();
        assertGt(vault.supplied(0), before0 - 1, "stays put: honest demand");
    }

    function test_onlyOurReactiveCanMoveMoney() public {
        vm.prank(CALLBACK_PROXY);
        vm.expectRevert();
        vault.rebalance(makeAddr("other"), 2, 0, 10_000, 0, 0, 1);
        vm.expectRevert();
        vault.rebalance(address(rx), 2, 0, 10_000, 0, 0, 1);
    }
}
