//! Subway's subscription cards. Native browser forms share the same snapshot.
use rune::{
    App, AppHandle, AppSpec, Color, Cursor, Cx, El, Image, ImageCache, Span, TextStyle, col, el,
    row, text,
};
use serde_json::Value;
use std::{cell::RefCell, collections::HashMap};
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_name=subwayAction,js_namespace=window)]
    fn activate(action: &str);
}
thread_local! {static HANDLE:RefCell<Option<AppHandle<State>>>=const{RefCell::new(None)};}

#[derive(Default)]
struct State {
    data: Value,
    images: HashMap<&'static str, Image>,
    cache: Option<ImageCache>,
}
const INK: &str = "#f4f4f5";
const SUB: &str = "#b5b6bc";
const LINE: &str = "#313235";
const SURFACE: &str = "#191a1d";
const BG: &str = "#101113";
const ACCENTS: [&str; 3] = ["#00ab65", "#ff7632", "#3882f3"];
const MARKS: [&str; 3] = ["openai", "claude", "gemini"];
fn c(code: &str) -> Color {
    rune::color::hex(code).unwrap()
}
fn val<'a>(v: &'a Value, key: &str) -> &'a str {
    v[key].as_str().unwrap_or("")
}
fn list<'a>(v: &'a Value, key: &str) -> &'a [Value] {
    v[key].as_array().map(Vec::as_slice).unwrap_or_default()
}
fn t(value: impl Into<String>, size: f32, weight: f32, color: &str) -> El {
    let tracking = if size >= 20. { -size * 0.047 } else { -0.15 };
    text(value)
        .font(
            TextStyle::new(size, weight)
                .tracking(tracking)
                .lh((size * 1.28).ceil()),
        )
        .color(c(color))
}
fn small(v: impl Into<String>) -> El {
    t(v, 12., 400., SUB)
}
fn line() -> El {
    row().center_y()
}
fn gap() -> El {
    el().grow(1.)
}
fn hr() -> El {
    el().w_full().h(1.).fill(c(LINE))
}
fn click(e: El, key: String, name: &str) -> El {
    e.key(key.clone())
        .role("button")
        .label(name.to_owned())
        .focusable(true)
        .cursor(Cursor::Pointer)
        .on_press(move |_: &mut State| activate(&key))
}
fn picture(s: &State, key: &str, size: f32) -> El {
    let box_ = el().size(size, size);
    if let Some(img) = s.images.get(key) {
        box_.pixels(img.pixels())
    } else {
        box_
    }
}
fn mark(s: &State, key: &str, size: f32) -> El {
    let fill = "#f5f5f5";
    el().size(size, size)
        .center()
        .radius(size / 2.)
        .fill(c(fill))
        .child(picture(s, key, size * 0.67))
}
fn gauge(v: &Value, w: f32, color: &str, h: f32) -> El {
    let pct = v["left"].as_f64().unwrap_or_default().clamp(0., 100.) as f32;
    el().w(w)
        .h(h)
        .radius(1.)
        .fill(c("#393a3d"))
        .child(el().w(w * pct / 100.).h(h).radius(1.).fill(c(color)))
}
fn heading(name: &str, compact: bool) -> El {
    t(name, if compact { 26. } else { 32. }, 700., INK)
}

fn subscription(s: &State, v: &Value, i: usize, w: f32, compact: bool) -> El {
    let name = val(v, "name");
    let head = line()
        .gap(if compact { 9. } else { 12. })
        .child(mark(s, MARKS[i], if compact { 36. } else { 40. }))
        .child(heading(name, compact))
        .child(gap());
    // A single text run gives both sizes the same typographic baseline.
    let value = val(v, "reading");
    let label = val(v, "label");
    let content = format!("{value}  {label}");
    let suffix = Span::new(value.len(), content.len())
        .size(12.)
        .weight(450.)
        .color(c(SUB));
    let size = if compact { 20. } else { 27. };
    let reading = text(content)
        .font(
            TextStyle::new(size, 650.)
                .tracking(-0.22)
                .lh((size * 1.28).ceil()),
        )
        .color(c(INK))
        .spans(vec![suffix]);
    let mut block = col().w(w).gap(7.);
    block = if compact && w >= 320. {
        block.child(head.child(reading))
    } else {
        block.child(head).child(reading)
    };
    block = block
        .child(gauge(v, w, ACCENTS[i], if compact { 5. } else { 7. }))
        .child(small(val(v, "caption")).truncate());
    click(block, format!("provider:{i}"), name)
}
fn detail(s: &State, v: &Value, i: usize, w: f32) -> El {
    let inner = w - 28.;
    let mut panel = col().w_full().px(14.).radius(12.).fill(c(SURFACE));
    for (j, m) in list(v, "detail").iter().enumerate() {
        if j > 0 {
            panel = panel.child(hr())
        }
        let mut body = col().py(13.).gap(9.).w_full().child(
            line()
                .gap(8.)
                .child(picture(s, val(m, "device"), 35.))
                .child(t(val(m, "name"), 14., 600., INK))
                .child(gap())
                .child(small(val(m, "plan")).shrink().wrap()),
        );
        for win in list(m, "windows") {
            body = body
                .child(
                    line()
                        .child(t(val(win, "label"), 12., 500., INK).shrink().wrap())
                        .child(gap())
                        .child(small(val(win, "reset")).shrink().wrap()),
                )
                .child(gauge(win, inner, ACCENTS[i], 4.));
        }
        let models = list(m, "models");
        if !models.is_empty() {
            body = body.child(small(format!("Models ({})", models.len())));
            let n = ((inner + 6.) / 160.).floor().clamp(2., 5.) as usize;
            let cell = (inner + 6.) / n as f32 - 6.;
            for group in models.chunks(n) {
                let mut r = row().gap(6.);
                for model in group {
                    r = r.child(
                        col()
                            .w(cell)
                            .py(8.)
                            .px(10.)
                            .justify_center()
                            .fill(c("#25262a"))
                            .radius(7.)
                            .child(
                                t(
                                    val(model, "name"),
                                    if w < 450. { 12. } else { 13. },
                                    500.,
                                    INK,
                                )
                                .wrap_anywhere(),
                            ),
                    )
                }
                body = body.child(r)
            }
        }
        panel = panel.child(body)
    }
    panel
}
fn view(s: &State, cx: &mut Cx<State>) -> El {
    let w = cx
        .layout_size("catalog")
        .map(|v| v[0])
        .unwrap_or(820.)
        .max(260.);
    let compact = w < 680.;
    let mut root = col().w_full().key("catalog").fill(c(BG)).child(el().h(23.));
    let mut subs = if compact {
        col().gap(12.)
    } else {
        row().gap(28.)
    };
    let mut expanded = None;
    for (i, v) in list(&s.data, "subs").iter().enumerate() {
        if compact && i > 0 {
            subs = subs.child(hr())
        }
        subs = subs.child(subscription(
            s,
            v,
            i,
            if compact { w } else { (w - 56.) / 3. },
            compact,
        ));
        if v["open"] == true {
            expanded = Some(detail(s, v, i, w))
        }
    }
    root = root.child(subs.w_full());
    if let Some(panel) = expanded {
        root = root.child(el().h(14.)).child(panel)
    }
    root.child(el().h(22.))
}
#[wasm_bindgen]
pub fn update(json: &str) {
    if let Ok(data) = serde_json::from_str(json) {
        HANDLE.with_borrow(|h| {
            if let Some(h) = h {
                h.update(move |s, _| s.data = data)
            }
        })
    }
}
#[wasm_bindgen]
pub fn mount(json: &str) -> Result<(), JsValue> {
    let mut spec = AppSpec::new("Subway", (860., 550.), State::default, view);
    spec.setup = Some(|s, waker| {
        let cache = ImageCache::new(waker);
        macro_rules! load {
            ($name:literal,$file:literal) => {
                s.images
                    .insert($name, cache.svg(&include_bytes!($file)[..], 48., 3.));
            };
        }
        load!("openai", "../target/marks/openai.svg");
        load!("claude", "../target/marks/claude.svg");
        load!("gemini", "../target/marks/gemini.svg");
        load!("laptop", "../../subway/dashboard/devices/laptop.svg");
        load!("mini", "../../subway/dashboard/devices/mini.svg");
        load!("studio", "../../subway/dashboard/devices/studio.svg");
        load!("desktop", "../../subway/dashboard/devices/desktop.svg");
        load!("cloud", "../../subway/dashboard/devices/cloud.svg");
        s.cache = Some(cache);
    });
    let app = App::new(spec).canvas_id("board").fit_content_height();
    HANDLE.with_borrow_mut(|h| *h = Some(app.handle()));
    update(json);
    app.try_run().map_err(|e| JsValue::from_str(&e.to_string()))
}
