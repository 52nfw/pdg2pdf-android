//! 超星 PDG 容器里的单页 DjVu 载荷 → PNM（PBM/PGM/PPM）光栅。
//!
//! 底座是 djvu-rs（MIT，从 DjVu v3 公开规范重写，不依赖 GPL 的 DjVuLibre）。
//! 对外只暴露一个 C ABI：`pdg_djvu_to_pnm`，由 Python（ctypes）和 JNI 侧共用。
//!
//! 返回格式按内容自动判定，语义与 `ddjvu -format=pnm` 一致：
//! 纯黑白 → P4，灰度 → P5，彩色 → P6。这样引擎侧可以原样复用既有的 PNM 通路。

use std::cell::RefCell;
use std::ffi::CString;
use std::os::raw::{c_char, c_int};
use std::slice;

use djvu_rs::djvu_document::DjVuDocument;
use djvu_rs::djvu_render::{render_pixmap, RenderOptions};

thread_local! {
    static LAST_ERROR: RefCell<CString> = RefCell::new(CString::new("").unwrap());
}

fn set_error(msg: impl AsRef<str>) {
    let clean = msg.as_ref().replace('\0', " ");
    LAST_ERROR.with(|slot| {
        *slot.borrow_mut() = CString::new(clean).unwrap_or_else(|_| CString::new("error").unwrap());
    });
}

/// 取最近一次失败的原因（UTF-8，指向线程内缓冲区，调用方不得释放）。
#[no_mangle]
pub extern "C" fn pdg_djvu_last_error() -> *const c_char {
    LAST_ERROR.with(|slot| slot.borrow().as_ptr())
}

/// 释放 `pdg_djvu_to_pnm` 返回的缓冲区。
///
/// # Safety
/// `ptr`/`len` 必须是上一次 `pdg_djvu_to_pnm` 原样返回的一对值。
#[no_mangle]
pub unsafe extern "C" fn pdg_djvu_free_pnm(ptr: *mut u8, len: usize) {
    if !ptr.is_null() && len > 0 {
        drop(unsafe { Vec::from_raw_parts(ptr, len, len) });
    }
}

fn is_bitonal(rgba: &[u8]) -> bool {
    rgba.chunks_exact(4).all(|p| {
        p[0] == p[1] && p[1] == p[2] && (p[0] == 0x00 || p[0] == 0xff)
    })
}

fn is_gray(rgba: &[u8]) -> bool {
    rgba.chunks_exact(4).all(|p| p[0] == p[1] && p[1] == p[2])
}

/// 把一页 DjVu 渲染成 PNM。
///
/// 成功返回缓冲区指针并写出 `out_len`/`out_w`/`out_h`/`out_dpi`，
/// 失败返回 NULL，原因用 `pdg_djvu_last_error` 取。
///
/// # Safety
/// `data` 必须指向至少 `len` 个可读字节；四个 out 指针都必须非空。
#[no_mangle]
pub unsafe extern "C" fn pdg_djvu_to_pnm(
    data: *const u8,
    len: usize,
    out_len: *mut usize,
    out_w: *mut c_int,
    out_h: *mut c_int,
    out_dpi: *mut c_int,
) -> *mut u8 {
    if data.is_null() || len == 0 {
        set_error("empty DjVu payload");
        return std::ptr::null_mut();
    }
    let bytes = unsafe { slice::from_raw_parts(data, len) };

    let doc = match DjVuDocument::parse(bytes) {
        Ok(d) => d,
        Err(e) => {
            set_error(format!("DjVu parse failed: {e}"));
            return std::ptr::null_mut();
        }
    };
    if doc.page_count() == 0 {
        set_error("DjVu document has no pages");
        return std::ptr::null_mut();
    }
    let page = match doc.page(0) {
        Ok(p) => p,
        Err(e) => {
            set_error(format!("DjVu page 0 unavailable: {e}"));
            return std::ptr::null_mut();
        }
    };

    let (w, h, dpi) = (page.width() as u32, page.height() as u32, page.dpi() as u32);
    if w == 0 || h == 0 {
        set_error("DjVu page has zero size");
        return std::ptr::null_mut();
    }

    let opts = RenderOptions::new(w, h);
    let pix = match render_pixmap(page, &opts) {
        Ok(p) => p,
        Err(e) => {
            set_error(format!("DjVu render failed: {e}"));
            return std::ptr::null_mut();
        }
    };

    let (pw, ph) = (pix.width, pix.height);
    let rgba = &pix.data;
    let mut out: Vec<u8> = Vec::new();
    // PNM 规范：P4 没有 maxval，P5/P6 必须有（漏写会让 PIL 把像素当头部解析）。
    let bitonal = is_bitonal(rgba);
    let gray = bitonal || is_gray(rgba);
    let header = if bitonal {
        format!("P4\n{} {}\n", pw, ph)
    } else if gray {
        format!("P5\n{} {}\n255\n", pw, ph)
    } else {
        format!("P6\n{} {}\n255\n", pw, ph)
    };
    out.extend_from_slice(header.as_bytes());

    if bitonal {
        let stride = (pw as usize + 7) / 8;
        out.resize(out.len() + stride * ph as usize, 0);
        let base = out.len() - stride * ph as usize;
        for y in 0..ph as usize {
            for x in 0..pw as usize {
                if rgba[(y * pw as usize + x) * 4] == 0 {
                    out[base + y * stride + x / 8] |= 0x80 >> (x % 8);
                }
            }
        }
    } else if gray {
        out.reserve(pw as usize * ph as usize);
        for px in rgba.chunks_exact(4) {
            out.push(px[0]);
        }
    } else {
        out.reserve(pw as usize * ph as usize * 3);
        for px in rgba.chunks_exact(4) {
            out.extend_from_slice(&px[0..3]);
        }
    }

    let total = out.len();
    let boxed = out.into_boxed_slice();
    let ptr = Box::into_raw(boxed) as *mut u8;

    unsafe {
        if !out_len.is_null() { *out_len = total; }
        if !out_w.is_null() { *out_w = pw as c_int; }
        if !out_h.is_null() { *out_h = ph as c_int; }
        if !out_dpi.is_null() { *out_dpi = dpi as c_int; }
    }
    ptr
}
