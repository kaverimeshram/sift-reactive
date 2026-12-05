// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {AbstractReactive} from "@reactive/base/AbstractReactive.sol";
import {ISystemContract} from "@reactive/interfaces/ISystemContract.sol";
import {Math} from "@openzeppelin/contracts/utils/math/Math.sol";
import {MorphoEvents} from "./IMorpho.sol";
import {SiftModel} from "./SiftModel.sol";

/// @title SiftReactive
/// @notice Runs on Reactive Network. For each of a vault's Morpho markets it keeps live features from events
/// (utilization and its recent change from Morpho, the collateral's real price from its Uniswap v3 pool, the
/// oracle's price) and scores every market with a neural model on every event. Money leaves a market the
/// model calls a trap, and drifts away from markets scored much riskier than the safest one.
contract SiftReactive is AbstractReactive, SiftModel {
    uint64 private constant CALLBACK_GAS = 1_200_000;
    uint256 public constant COOLDOWN_BLOCKS = 3;
    uint256 public constant DRIFT_BPS = 3_000;

    bytes32 private constant SWAP_V3 = keccak256("Swap(address,address,int256,int256,uint160,uint128,int24)");
    bytes32 private constant PRICE_SET = keccak256("PriceSet(uint256)");

    struct MarketCfg {
        bytes32 id;
        address oracle;       // emits PriceSet(uint256) if oracleEmits, else fixed
        bool oracleEmits;
        uint256 oraclePrice;  // initial (or fixed) oracle price, 1e36 scale
        address pool;         // Uniswap v3 pool collateral/loan
        bool collateralIsToken0;
        uint256 lltvBps;
    }

    struct MarketState {
        uint256 supply;
        uint256 borrow;
        uint256 vaultSupply;
        uint256 refPrice;
        uint256 oraclePrice;
        int256 utilSnap;
        uint256 snapTime;
        int256 risk;
        uint256 lastMoveBlock;
        uint8 strikes;
    }

    uint256 public immutable chainId_;
    address public immutable morpho;
    address public immutable vault;
    int256 public immutable dangerThreshold;
    int256 public immutable driftGap;
    uint256 public immutable window;

    MarketCfg[] public cfgs;
    MarketState[] public states;

    event Scored(uint8 indexed market, int256 utilBps, int256 utilDeltaBps, int256 oraclePremiumBps, int256 risk, uint256 originBlock);
    event MoveRequested(uint8 indexed from, uint8 indexed to, uint256 bps, int256 riskFrom, int256 riskTo, uint256 originBlock);

    constructor(
        uint256 chainId__,
        address morpho_,
        address vault_,
        MarketCfg[] memory cfgs_,
        int256[32] memory w1_,
        int256[8] memory b1_,
        int256[8] memory w2_,
        int256 b2_,
        int256 dangerThreshold_,
        int256 driftGap_,
        uint256 window_
    ) payable SiftModel(w1_, b1_, w2_, b2_) {
        chainId_ = chainId__;
        morpho = morpho_;
        vault = vault_;
        dangerThreshold = dangerThreshold_;
        driftGap = driftGap_;
        window = window_;
        bytes32[5] memory topics = [
            MorphoEvents.SUPPLY, MorphoEvents.WITHDRAW, MorphoEvents.BORROW, MorphoEvents.REPAY, MorphoEvents.ACCRUE_INTEREST
        ];
        for (uint256 m; m < cfgs_.length; ++m) {
            MarketCfg memory c = cfgs_[m];
            cfgs.push(c);
            MarketState memory s;
            s.oraclePrice = c.oraclePrice;
            states.push(s);
            for (uint256 i; i < topics.length; ++i) {
                SYSTEM.subscribe(chainId__, morpho_, uint256(topics[i]), uint256(c.id), REACTIVE_IGNORE, REACTIVE_IGNORE);
            }
            SYSTEM.subscribe(chainId__, c.pool, uint256(SWAP_V3), REACTIVE_IGNORE, REACTIVE_IGNORE, REACTIVE_IGNORE);
            if (c.oracleEmits) {
                SYSTEM.subscribe(chainId__, c.oracle, uint256(PRICE_SET), REACTIVE_IGNORE, REACTIVE_IGNORE, REACTIVE_IGNORE);
            }
        }
    }

    function marketCount() external view returns (uint256) {
        return cfgs.length;
    }

    function features(uint8 m) public view returns (int256[4] memory x) {
        MarketState memory s = states[m];
        int256 util = s.supply == 0 ? int256(0) : int256(Math.mulDiv(s.borrow, 10_000, s.supply));
        int256 premium;
        if (s.refPrice != 0) {
            premium = (int256(s.oraclePrice) - int256(s.refPrice)) * 10_000 / int256(s.refPrice);
            if (premium < -5_000) premium = -5_000;
            if (premium > 50_000) premium = 50_000;
        }
        x[0] = util;
        x[1] = s.snapTime == 0 ? int256(0) : util - s.utilSnap;
        x[2] = premium;
        x[3] = int256(cfgs[m].lltvBps);
    }

    function react(LogRecord calldata log) external onlySystem {
        if (log.chainId != chainId_) return;
        bytes32 t0 = bytes32(log.topic0);
        for (uint8 m; m < cfgs.length; ++m) {
            MarketCfg memory c = cfgs[m];
            MarketState storage s = states[m];
            bool mine = (log.contractAddress == c.pool && t0 == SWAP_V3)
                || (c.oracleEmits && log.contractAddress == c.oracle && t0 == PRICE_SET)
                || (log.contractAddress == morpho && bytes32(log.topic1) == c.id);
            if (!mine) continue;
            // Roll the window BEFORE applying the event, so a burst is measured against the window's start.
            _snapshot(m);
            if (log.contractAddress == c.pool && t0 == SWAP_V3) {
                (,, uint160 sqrtPriceX96,,) = abi.decode(log.data, (int256, int256, uint160, uint128, int24));
                uint256 p128 = Math.mulDiv(sqrtPriceX96, sqrtPriceX96, 1 << 64);
                s.refPrice = c.collateralIsToken0 ? Math.mulDiv(p128, 1e36, 1 << 128) : Math.mulDiv(1e36, 1 << 128, p128);
            } else if (c.oracleEmits && log.contractAddress == c.oracle && t0 == PRICE_SET) {
                s.oraclePrice = abi.decode(log.data, (uint256));
            } else {
                _applyMorpho(s, t0, log);
            }
            _decide(log.blockNumber);
            return;
        }
    }

    function _applyMorpho(MarketState storage s, bytes32 t0, LogRecord calldata log) internal {
        if (t0 == MorphoEvents.SUPPLY) {
            (uint256 a,) = abi.decode(log.data, (uint256, uint256));
            s.supply += a;
            if (address(uint160(log.topic3)) == vault) s.vaultSupply += a;
        } else if (t0 == MorphoEvents.WITHDRAW) {
            (, uint256 a,) = abi.decode(log.data, (address, uint256, uint256));
            s.supply = _sub(s.supply, a);
            if (address(uint160(log.topic2)) == vault) s.vaultSupply = _sub(s.vaultSupply, a);
        } else if (t0 == MorphoEvents.BORROW) {
            (, uint256 a,) = abi.decode(log.data, (address, uint256, uint256));
            s.borrow += a;
        } else if (t0 == MorphoEvents.REPAY) {
            (uint256 a,) = abi.decode(log.data, (uint256, uint256));
            s.borrow = _sub(s.borrow, a);
        } else if (t0 == MorphoEvents.ACCRUE_INTEREST) {
            (, uint256 interest,) = abi.decode(log.data, (uint256, uint256, uint256));
            s.supply += interest;
            s.borrow += interest;
        }
    }

    /// @dev Utilization change is measured against a snapshot refreshed every `window` seconds.
    function _snapshot(uint8 m) internal {
        MarketState storage s = states[m];
        if (s.supply == 0) return;
        if (s.snapTime == 0 || block.timestamp >= s.snapTime + window) {
            s.utilSnap = s.supply == 0 ? int256(0) : int256(Math.mulDiv(s.borrow, 10_000, s.supply));
            s.snapTime = block.timestamp;
        }
    }

    function _decide(uint256 originBlock) internal {
        uint256 n = cfgs.length;
        uint8 safest;
        for (uint8 m; m < n; ++m) {
            int256[4] memory x = features(m);
            int256 r = infer(x);
            states[m].risk = r;
            emit Scored(m, x[0], x[1], x[2], r, originBlock);
        }
        for (uint8 m = 1; m < n; ++m) {
            if (states[m].risk < states[safest].risk) safest = m;
        }
        for (uint8 m; m < n; ++m) {
            MarketState storage s = states[m];
            if (m == safest || s.vaultSupply == 0) continue;
            if (s.lastMoveBlock != 0 && block.number < s.lastMoveBlock + COOLDOWN_BLOCKS) continue;
            int256 rs = states[safest].risk;
            if (s.risk >= dangerThreshold) {
                _move(m, safest, 10_000, s.risk, rs, originBlock);
            } else if (s.risk - rs >= driftGap) {
                if (++s.strikes >= 2) _move(m, safest, DRIFT_BPS, s.risk, rs, originBlock);
            } else {
                s.strikes = 0;
            }
        }
    }

    function _move(uint8 from, uint8 to, uint256 bps, int256 rf, int256 rt, uint256 originBlock) internal {
        states[from].lastMoveBlock = block.number;
        states[from].strikes = 0;
        SYSTEM.requestCallbackV_1_0(
            ISystemContract.CallbackConfiguration_V_1_0({
                chainId: chainId_,
                recipient: vault,
                gasLimit: CALLBACK_GAS,
                payload: abi.encodeWithSignature(
                    "rebalance(address,uint8,uint8,uint256,int256,int256,uint256)", address(0), from, to, bps, rf, rt, originBlock
                )
            })
        );
        emit MoveRequested(from, to, bps, rf, rt, originBlock);
    }

    function _sub(uint256 a, uint256 b) internal pure returns (uint256) {
        return a > b ? a - b : 0;
    }
}
