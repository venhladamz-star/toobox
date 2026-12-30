fn main() {
    println!("cargo:rerun-if-changed=assets/logo.ico");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
        return;
    }
    let mut res = winresource::WindowsResource::new();
    res.set_icon("assets/logo.ico");
    res.set("ProductName", "Toolbox");
    res.set("FileDescription", "Toolbox — bộ công cụ tiện ích Windows");
    res.set("ProductVersion", "2.10.0");
    res.set("FileVersion", "2.10.0");
    res.set("OriginalFilename", "Toolbox.exe");
    if let Err(err) = res.compile() {
        println!("cargo:warning=winresource: {err}");
    }
}
