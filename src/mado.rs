//! ウィンドウの位置・大きさ・拡大の倍率を覚えて、次に開いたときに戻す。
use std::fs;
use std::path::Path;

use serde_json::{json, Value};
use tao::dpi::{LogicalSize, PhysicalPosition, PhysicalSize};
use tao::event_loop::EventLoop;
use tao::window::{Window, WindowBuilder};

pub struct Basho {
    kaku: Option<[i32; 4]>, // 最大化していないときの [左, 上, 幅, 高さ] (画面の点)
    saidai: bool,
    pub kakudai: f64,
}

impl Basho {
    pub fn yomu(p: &Path) -> Self {
        let o: Value = fs::read(p).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        let k: Vec<i32> = o["kaku"].as_array().map(|l| l.iter().filter_map(|x| x.as_i64()).map(|x| x as i32).collect()).unwrap_or_default();
        Basho { kaku: k.try_into().ok(), saidai: o["saidai"].as_bool().unwrap_or(true), kakudai: o["kakudai"].as_f64().filter(|x| (0.25..=5.0).contains(x)).unwrap_or(1.0) }
    }

    pub fn nokosu(&self, p: &Path) {
        let t = p.with_extension("tmp");
        if fs::write(&t, json!({"kaku": self.kaku, "saidai": self.saidai, "kakudai": self.kakudai}).to_string()).is_ok() {
            let _ = fs::rename(&t, p);
        }
    }

    /// 覚えている位置にする。外したモニターの上なら、位置だけ忘れる
    pub fn ireru<T>(&self, b: WindowBuilder, el: &EventLoop<T>) -> WindowBuilder {
        let b = b.with_min_inner_size(LogicalSize::new(720.0, 480.0)).with_maximized(self.saidai);
        let Some([x, y, w, h]) = self.kaku else { return b.with_inner_size(LogicalSize::new(1440.0, 860.0)) };
        let mieru = el.available_monitors().any(|m| {
            let (p, s) = (m.position(), m.size());
            x + w > p.x + 120 && x < p.x + s.width as i32 - 120 && y >= p.y - 20 && y < p.y + s.height as i32 - 80
        });
        let b = b.with_inner_size(PhysicalSize::new(w.max(200) as u32, h.max(200) as u32));
        if mieru { b.with_position(PhysicalPosition::new(x, y)) } else { b }
    }

    /// いまの位置を控える
    pub fn miru(&mut self, w: &Window) {
        self.saidai = w.is_maximized();
        if !self.saidai {
            if let Ok(p) = w.outer_position() {
                let s = w.inner_size();
                self.kaku = Some([p.x, p.y, s.width as i32, s.height as i32]);
            }
        }
    }
}
