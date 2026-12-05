// SPDX-License-Identifier: MIT
pragma solidity ^0.8.29;

import {Script} from "forge-std/Script.sol";
import {stdJson} from "forge-std/StdJson.sol";
import {SiftReactive} from "../src/SiftReactive.sol";

/// Lasna: SiftReactive with the trained weights from model/weights.json.
contract DeployReactive is Script {
    using stdJson for string;

    function run() external {
        uint256 pk = vm.envUint("PRIVATE_KEY");
        string memory d = vm.readFile("deployments/base-sepolia.json");
        string memory w = vm.readFile("model/weights.json");
        SiftReactive.MarketCfg[] memory cfgs = new SiftReactive.MarketCfg[](3);
        for (uint256 m; m < 3; ++m) {
            string memory k = vm.toString(m);
            cfgs[m] = SiftReactive.MarketCfg(
                d.readBytes32(string.concat(".marketId", k)),
                d.readAddress(string.concat(".oracle", k)),
                d.readBool(string.concat(".oracleEmits", k)),
                1e36,
                d.readAddress(string.concat(".pool", k)),
                d.readBool(string.concat(".collateralIsToken0", k)),
                8600
            );
        }
        int256[32] memory w1;
        int256[8] memory b1;
        int256[8] memory w2;
        for (uint256 h; h < 8; ++h) {
            for (uint256 i; i < 4; ++i) w1[h * 4 + i] = w.readInt(string.concat(".W1[", vm.toString(h), "][", vm.toString(i), "]"));
            b1[h] = w.readInt(string.concat(".B1[", vm.toString(h), "]"));
            w2[h] = w.readInt(string.concat(".W2[", vm.toString(h), "]"));
        }
        vm.startBroadcast(pk);
        // Exit at -2.5e8 (97% of trap days caught at 78% precision on the training data); drift gap 1e8; 1-day window.
        new SiftReactive{value: 2 ether}(
            84532, d.readAddress(".morpho"), d.readAddress(".vault"), cfgs, w1, b1, w2, w.readInt(".B2"), -250_000_000, 100_000_000, 1 days
        );
        vm.stopBroadcast();
    }
}
