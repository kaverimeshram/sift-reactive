// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Script} from "forge-std/Script.sol";
import {IMorpho, MarketParams} from "../src/IMorpho.sol";
import {TestToken} from "../src/TestToken.sol";
import {FixedPriceOracle} from "../src/FixedPriceOracle.sol";
import {PushOracle} from "../src/PushOracle.sol";
import {SiftVault} from "../src/SiftVault.sol";

interface IUniV3Factory { function createPool(address, address, uint24) external returns (address); }
interface IUniV3Pool { function initialize(uint160) external; function token0() external view returns (address); }
interface INPM {
    struct MintParams { address token0; address token1; uint24 fee; int24 tickLower; int24 tickUpper; uint256 amount0Desired; uint256 amount1Desired; uint256 amount0Min; uint256 amount1Min; address recipient; uint256 deadline; }
    function mint(MintParams calldata) external payable returns (uint256, uint128, uint256, uint256);
}

/// Base Sepolia: one loan token, three Morpho markets (two with live oracles, one hardcoded at $1),
/// a Uniswap v3 pool per collateral, and the SiftVault. No supply yet: the reactive contract must see it all.
contract DeployBase is Script {
    IMorpho constant MORPHO = IMorpho(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb);
    address constant IRM = 0x46415998764C29aB2a25CbeA6254146D50D22687;
    address constant CALLBACK_PROXY = 0x476F44b11F5C942c58f4c8E3d0300E5710743585;
    IUniV3Factory constant V3 = IUniV3Factory(0x4752ba5DBc23f44D87826276BF6Fd6b1C372aD24);
    INPM constant NPM = INPM(0x27F971cb582BF9E50F397e4d29a5C7A34f11faA2);

    function run() external {
        uint256 pk = vm.envUint("PRIVATE_KEY");
        address rx = vm.envAddress("RX_ADDR");
        address me = vm.addr(pk);
        string memory o = "base";
        vm.startBroadcast(pk);
        TestToken usd = new TestToken("Sift Test USD", "tUSD");
        MarketParams[] memory params = new MarketParams[](3);
        string[3] memory names = ["tWETH", "tSTETH", "tUSR"];
        for (uint256 m; m < 3; ++m) {
            TestToken c = new TestToken(names[m], names[m]);
            address oracle = m < 2 ? address(new PushOracle(1e36)) : address(new FixedPriceOracle(1e36));
            params[m] = MarketParams(address(usd), address(c), oracle, IRM, 0.86e18);
            MORPHO.createMarket(params[m]);
            address pool = V3.createPool(address(usd), address(c), 3000);
            IUniV3Pool(pool).initialize(uint160(1 << 96));
            bool c0 = IUniV3Pool(pool).token0() == address(c);
            usd.mint(me, 50_000e18);
            c.mint(me, 50_000e18);
            usd.approve(address(NPM), type(uint256).max);
            c.approve(address(NPM), type(uint256).max);
            (address t0, address t1) = c0 ? (address(c), address(usd)) : (address(usd), address(c));
            NPM.mint(INPM.MintParams(t0, t1, 3000, -887220, 887220, 50_000e18, 50_000e18, 0, 0, me, block.timestamp + 600));
            string memory k = vm.toString(m);
            vm.serializeAddress(o, string.concat("collateral", k), address(c));
            vm.serializeAddress(o, string.concat("oracle", k), oracle);
            vm.serializeBool(o, string.concat("oracleEmits", k), m < 2);
            vm.serializeAddress(o, string.concat("pool", k), pool);
            vm.serializeBool(o, string.concat("collateralIsToken0", k), c0);
            vm.serializeBytes32(o, string.concat("marketId", k), keccak256(abi.encode(params[m])));
        }
        SiftVault vault = new SiftVault{value: 0.003 ether}(MORPHO, params, CALLBACK_PROXY, rx);
        vm.stopBroadcast();
        vm.serializeAddress(o, "tUSD", address(usd));
        vm.serializeAddress(o, "vault", address(vault));
        vm.serializeAddress(o, "reactive", rx);
        string memory json = vm.serializeAddress(o, "morpho", address(MORPHO));
        vm.writeJson(json, "./deployments/base-sepolia.json");
    }
}
