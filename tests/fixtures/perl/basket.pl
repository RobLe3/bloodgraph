use strict;
use Market::Cost ();
package Cart {
    sub cents { 2 }
    sub total { return cents() + Market::Cost::net() }
    sub pair { return Market::Cost::cents() + Market::Cost::cents() }
    sub label { return 'Market::Cost::net()' }
    sub saved { return \&Market::Cost::net }
}
package Refund;
sub cents { 5 }
sub fee { return cents() }
1;
