const table = @import("billing/price.zig");
const api = @import("billing/api.zig");
const direct = @import("billing/price.zig").fee;
fn base() i32 { return 4; }
export fn basket() i32 { return table.combine(base(), table.fee()); }
export fn twice() i32 { return direct() + direct(); }
export fn local() i32 {
    const other = @import("alt/price.zig");
    return other.fee();
}
export fn inlineFee() i32 { return @import("billing/price.zig").fee(); }
export fn viaApi() i32 { return api.charge(); }
export fn saved() i32 { const saved_fn = table.fee; _ = saved_fn; return 0; }
