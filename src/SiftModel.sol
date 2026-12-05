// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

/// @title SiftModel
/// @notice Integer inference for a 4-8-1 ReLU MLP trained off-chain on real Morpho market history.
/// Inputs are basis points. hidden_j = relu((sum_i W1[j][i] * x_i + b1_j) / 1e4); out = sum_j W2_j * hidden_j + b2.
/// Every weight is an integer scaled by 1e4. Higher out = closer to a trap market.
abstract contract SiftModel {
    uint256 internal constant N_IN = 4;
    uint256 internal constant N_HID = 8;
    int256 internal constant SCALE = 1e4;

    int256[32] internal w1;
    int256[8] internal b1;
    int256[8] internal w2;
    int256 internal b2;

    constructor(int256[32] memory w1_, int256[8] memory b1_, int256[8] memory w2_, int256 b2_) {
        w1 = w1_;
        b1 = b1_;
        w2 = w2_;
        b2 = b2_;
    }

    function infer(int256[4] memory x) public view returns (int256 out) {
        for (uint256 j; j < N_HID; ++j) {
            int256 acc = b1[j];
            for (uint256 i; i < N_IN; ++i) acc += w1[j * N_IN + i] * x[i];
            acc /= SCALE;
            if (acc > 0) out += w2[j] * acc;
        }
        out += b2;
    }
}
