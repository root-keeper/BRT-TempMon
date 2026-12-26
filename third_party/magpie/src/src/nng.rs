/* src/nng.rs
 *
 * Copyright 2025 Mission Center Developers
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

pub use nng_c_sys::nng_errno_enum::*;
pub use nng_c_sys::nng_log_level::*;
pub use nng_c_sys::*;
use prost::bytes::buf::UninitSlice;
use prost::bytes::BufMut;


pub const NNG_OK: i32 = 0;

pub struct Buffer {
    ptr: *mut u8,
    capacity: usize,
    len: usize,
}

impl Buffer {
    pub fn new(capacity: usize) -> Self {
        let ptr = unsafe { nng_alloc(capacity) as *mut u8 };
        if ptr.is_null() {
            panic!("Failed to allocate buffer");
        }

        Self {
            ptr,
            capacity,
            len: 0,
        }
    }

    pub fn send(self, socket: nng_socket) -> i32 {
        // NNG 1.12.4 copies the payload. Without ALLOC we own it on every return.
        unsafe { nng_send(socket, self.ptr.cast(), self.len, 0) }
    }
}

impl Drop for Buffer {
    fn drop(&mut self) {
        unsafe {
            nng_free(self.ptr as *mut std::ffi::c_void, self.capacity);
        }
    }
}

unsafe impl BufMut for Buffer {
    fn remaining_mut(&self) -> usize {
        self.capacity - self.len
    }

    unsafe fn advance_mut(&mut self, cnt: usize) {
        if cnt > self.remaining_mut() {
            panic!("Buffer overflow");
        }
        self.len += cnt;
    }

    fn chunk_mut(&mut self) -> &mut UninitSlice {
        let remaining = self.remaining_mut();

        if remaining == 0 {
            return UninitSlice::new(&mut []);
        }

        unsafe { UninitSlice::from_raw_parts_mut(self.ptr.add(self.len), remaining) }
    }
}

pub extern "C" fn nng_log_fn(
    level: nng_log_level::Type,
    _facility: nng_log_facility::Type,
    message_id: *const libc::c_char,
    message: *const libc::c_char,
) {
    let message_id = unsafe { std::ffi::CStr::from_ptr(message_id) };
    let message = unsafe { std::ffi::CStr::from_ptr(message) };

    match level {
        NNG_LOG_NONE => {}
        NNG_LOG_ERR => {
            log::error!("{:?}: {:?}", message_id, message);
        }
        NNG_LOG_WARN => {
            log::warn!("{:?}: {:?}", message_id, message);
        }
        NNG_LOG_NOTICE => {
            log::info!("{:?}: {:?}", message_id, message);
        }
        NNG_LOG_INFO => {
            log::info!("{:?}: {:?}", message_id, message);
        }
        NNG_LOG_DEBUG => {
            log::debug!("{:?}: {:?}", message_id, message);
        }
        _ => {}
    }
}

#[cfg(test)]
pub use ownership::{nng_alloc, nng_free, nng_send};

#[cfg(test)]
mod ownership {
    use super::*;
    use std::{cell::RefCell, collections::HashMap, ffi::c_void};

    #[derive(Default)]
    struct Trace {
        live: HashMap<usize, usize>,
        sent: usize,
        last: Vec<u8>,
        freed: usize,
        result: i32,
    }

    thread_local! { static TRACE: RefCell<Trace> = RefCell::default(); }

    pub unsafe fn nng_alloc(size: usize) -> *mut c_void {
        let ptr = nng_c_sys::nng_alloc(size);
        TRACE.with_borrow_mut(|t| assert_eq!(t.live.insert(ptr as usize, size), None));
        ptr
    }

    pub unsafe fn nng_free(ptr: *mut c_void, size: usize) {
        TRACE.with_borrow_mut(|t| {
            assert_eq!(t.live.remove(&(ptr as usize)), Some(size));
            t.freed += 1;
        });
        nng_c_sys::nng_free(ptr, size);
    }

    pub unsafe fn nng_send(_: nng_socket, ptr: *mut c_void, len: usize, flags: i32) -> i32 {
        let result = TRACE.with_borrow_mut(|t| {
            assert_eq!(t.live[&(ptr as usize)], len);
            t.last = std::slice::from_raw_parts(ptr.cast(), len).to_vec();
            t.sent += 1;
            t.result
        });
        if result == NNG_OK && flags & NNG_FLAG_ALLOC != 0 {
            nng_free(ptr, len);
        }
        result
    }

    #[test]
    fn reply_ownership() {
        for result in [NNG_OK, NNG_ENOMEM, NNG_ECLOSED] {
            TRACE.set(Trace { result, ..Trace::default() });
            for _ in 0..1000 {
                crate::handle_request(&[], nng_socket { id: 0 });
            }
            TRACE.with_borrow(|t| {
                assert_eq!((t.sent, t.freed, t.live.len()), (1000, 1000, 0), "rc={result}");
            });
        }
    }

    #[test]
    fn rejects_non_telemetry() {
        use magpie_platform::ipc::{Response, ResponseBody};
        use prost::Message;
        for request in [&[0x52, 0][..], &[0x2a, 0], &[0xff], &[]] {
            crate::handle_request(request, nng_socket { id: 0 });
            TRACE.with_borrow(|t| {
                let response = Response::decode(t.last.as_slice()).unwrap();
                assert!(matches!(response.body, Some(ResponseBody::Error(_))));
                assert!(t.live.is_empty());
            });
        }
    }
}
