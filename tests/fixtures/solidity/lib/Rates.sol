// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

library Units {
    function base() internal pure returns (uint) { return 7; }
}
library Rates {
    function fee(uint n) internal pure returns (uint) { return n + 1; }
    function fee() internal pure returns (uint) { return 3; }
    function extra(uint n) public pure returns (uint) { return n * 2; }
}
