use std::path::Path;
use std::process::Command;

fn main() {
    println!("cargo:rerun-if-changed=assets/logo.ico");
    println!("cargo:rerun-if-changed=../toolbox_backend.py");
    println!("cargo:rerun-if-changed=../runtime/python");
    println!("cargo:rerun-if-changed=build_bundle.py");
    let manifest = std::env::var("CARGO_MANIFEST_DIR").expect("CARGO_MANIFEST_DIR");
    let src_dir = Path::new(&manifest)
        .parent()
        .expect("frontend/ phai nam trong source-code/")
        .to_path_buf();
    let out_dir = std::env::var("OUT_DIR").expect("OUT_DIR");
    let bundle_zip = Path::new(&out_dir).join("backend_bundle.zip");
    let version = std::env::var("CARGO_PKG_VERSION").expect("CARGO_PKG_VERSION");
    let py = src_dir.join("runtime").join("python").join("python.exe");
    if !py.is_file() {
        panic!(
            "Thieu runtime Python de nhung vao exe: {}",
            py.display()
        );
    }
    let script = Path::new(&manifest).join("build_bundle.py");
    let status = Command::new(&py)
        .arg("-B")
        .arg("-X")
        .arg("utf8")
        .arg(&script)
        .arg(&src_dir)
        .arg(&bundle_zip)
        .arg(&version)
        .status()
        .expect("khong chay duoc python de tao backend_bundle.zip");
    if !status.success() {
        panic!("build_bundle.py that bai: {status}");
    }
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
        return;
    }
    let version = std::env::var("CARGO_PKG_VERSION")
        .expect("CARGO_PKG_VERSION phai co khi Cargo chay build script");
    let mut res = winresource::WindowsResource::new();
    res.set_icon("assets/logo.ico");
    res.set("ProductName", "Toolbox");
    res.set("FileDescription", "Toolbox");
    res.set("ProductVersion", &version);
    res.set("FileVersion", &version);
    res.set("OriginalFilename", "Toolbox.exe");
    if let Err(err) = res.compile() {
        panic!("winresource failed: {err}");
    }
}
