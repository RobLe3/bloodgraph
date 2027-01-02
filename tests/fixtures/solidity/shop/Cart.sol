// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;
import {Units, Rates as Charges} from "../lib/Rates.sol";

interface IFees {
    function fee() external view returns (uint);
}
contract Cart {
    function total(uint n) public pure returns (uint) {
        return Charges.extra(Charges.fee(n));
    }
    function twice() public pure returns (uint) {
        return Charges.fee() + Charges.fee();
    }
    function base() public pure returns (uint) {
        return Units.base();
    }
    function indirect(IFees Charges) public view returns (uint) {
        return Charges.fee();
    }
    function result(IFees input) external view returns (IFees Charges, uint amount) {
        Charges = input;
        amount = Charges.fee();
    }
}
