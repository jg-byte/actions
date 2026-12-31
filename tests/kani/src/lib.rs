// SPDX-License-Identifier: GPL-3.0-only

#[cfg(kani)]
#[kani::proof]
fn increment_overflows_at_the_upper_bound() {
    let value: u8 = kani::any();
    let result = value.checked_add(1);
    kani::cover!(result.is_none());
    assert_eq!(result.is_none(), value == u8::MAX);
}
