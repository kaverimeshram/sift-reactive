// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {IERC20} from "@openzeppelin/contracts/token/ERC20/IERC20.sol";
import {SafeERC20} from "@openzeppelin/contracts/token/ERC20/utils/SafeERC20.sol";
import {Math} from "@openzeppelin/contracts/utils/math/Math.sol";
import {AbstractCallback} from "@reactive/base/AbstractCallback.sol";
import {IPayable} from "@reactive/interfaces/IPayable.sol";
import {IMorpho, MarketParams} from "./IMorpho.sol";

/// @title SiftVault
/// @notice Pooled lender across up to three Morpho Blue markets with the same loan token. Allocation moves
/// only on callbacks from the Sift reactive contract, whose neural model scores every market on each event.
contract SiftVault is AbstractCallback {
    using SafeERC20 for IERC20;

    uint256 private constant VIRTUAL_SHARES = 1e6;
    uint256 private constant VIRTUAL_ASSETS = 1;

    IMorpho public immutable morpho;
    IERC20 public immutable loanToken;
    MarketParams[] internal _markets;
    bytes32[] public marketIds;

    uint256 public totalShares;
    mapping(address => uint256) public sharesOf;

    event Deposit(address indexed owner, uint256 assets, uint256 shares);
    event Withdraw(address indexed owner, uint256 shares, uint256 assets);
    event Rebalanced(uint8 indexed from, uint8 indexed to, uint256 assets, int256 riskFrom, int256 riskTo, uint256 originBlock);

    constructor(IMorpho morpho_, MarketParams[] memory markets_, address callbackProxy, address reactiveContract)
        payable
        AbstractCallback(IPayable(payable(callbackProxy)), reactiveContract)
    {
        require(markets_.length >= 2 && markets_.length <= 3, "2-3 markets");
        morpho = morpho_;
        loanToken = IERC20(markets_[0].loanToken);
        for (uint256 i; i < markets_.length; ++i) {
            require(markets_[i].loanToken == address(loanToken), "same loan token");
            _markets.push(markets_[i]);
            marketIds.push(keccak256(abi.encode(markets_[i])));
        }
        loanToken.forceApprove(address(morpho_), type(uint256).max);
    }

    function marketCount() external view returns (uint256) {
        return _markets.length;
    }

    function market(uint256 i) external view returns (MarketParams memory) {
        return _markets[i];
    }

    function supplied(uint256 i) public view returns (uint256) {
        (uint256 s,,) = morpho.position(marketIds[i], address(this));
        (uint128 tsa, uint128 tss,,,,) = morpho.market(marketIds[i]);
        return Math.mulDiv(s, uint256(tsa) + VIRTUAL_ASSETS, uint256(tss) + VIRTUAL_SHARES);
    }

    function freeLiquidity(uint256 i) public view returns (uint256) {
        (uint128 tsa,, uint128 tba,,,) = morpho.market(marketIds[i]);
        return tsa - tba;
    }

    function totalAssets() public view returns (uint256 t) {
        t = loanToken.balanceOf(address(this));
        for (uint256 i; i < _markets.length; ++i) t += supplied(i);
    }

    /// @notice New money is split evenly; the model moves it from there.
    function deposit(uint256 assets) external returns (uint256 shares) {
        uint256 ta = totalAssets();
        shares = totalShares == 0 ? assets : Math.mulDiv(assets, totalShares, ta);
        require(shares > 0, "zero shares");
        loanToken.safeTransferFrom(msg.sender, address(this), assets);
        totalShares += shares;
        sharesOf[msg.sender] += shares;
        uint256 each = assets / _markets.length;
        for (uint256 i; i < _markets.length; ++i) {
            uint256 amt = i == _markets.length - 1 ? assets - each * i : each;
            morpho.supply(_markets[i], amt, 0, address(this), "");
        }
        emit Deposit(msg.sender, assets, shares);
    }

    /// @notice Pro-rata exit, limited by each market's free cash.
    function withdraw(uint256 shares) external returns (uint256 out) {
        require(shares > 0 && shares <= sharesOf[msg.sender], "shares");
        for (uint256 i; i < _markets.length; ++i) {
            morpho.accrueInterest(_markets[i]);
            uint256 want = Math.mulDiv(supplied(i), shares, totalShares);
            uint256 amt = Math.min(want, freeLiquidity(i));
            if (amt > 0) {
                (uint256 a,) = morpho.withdraw(_markets[i], amt, 0, address(this), msg.sender);
                out += a;
            }
        }
        sharesOf[msg.sender] -= shares;
        totalShares -= shares;
        emit Withdraw(msg.sender, shares, out);
    }

    /// @notice Callback: move `bps` of the position in market `from` into market `to`, as far as `from` has cash.
    function rebalance(address sender, uint8 from, uint8 to, uint256 bps, int256 riskFrom, int256 riskTo, uint256 originBlock)
        external
        onlyServiceProvider
        onlyCallbackSender(sender)
    {
        require(from != to && bps <= 10_000, "args");
        MarketParams memory src = _markets[from];
        morpho.accrueInterest(src);
        uint256 amt = Math.min(Math.mulDiv(supplied(from), bps, 10_000), freeLiquidity(from));
        if (amt == 0) {
            emit Rebalanced(from, to, 0, riskFrom, riskTo, originBlock);
            return;
        }
        (uint256 got,) = morpho.withdraw(src, amt, 0, address(this), address(this));
        morpho.supply(_markets[to], got, 0, address(this), "");
        emit Rebalanced(from, to, got, riskFrom, riskTo, originBlock);
    }
}
