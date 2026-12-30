fn main() {
    println!("cargo:rerun-if-changed=assets/logo.ico");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
        return;
    }
    let version = std::env::var("CARGO_PKG_VERSION")
        .expect("CARGO_PKG_VERSION phải có khi Cargo chạy build script");
    let mut res = winresource::WindowsResource::new();
    res.set_icon("assets/logo.ico");
    res.set("ProductName", "Toolbox");
    res.set("FileDescription", "Toolbox — bộ công cụ tiện ích Windows");
    res.set("ProductVersion", &version);
    res.set("FileVersion", &version);
    res.set("OriginalFilename", "Toolbox.exe");
    if let Err(err) = res.compile() {
        panic!("winresource failed: {err}");
    }
}
