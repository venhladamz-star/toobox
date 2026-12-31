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
    let meta_path = Path::new(&out_dir).join("backend_bundle.meta");
    let script = Path::new(&manifest).join("build_bundle.py");
    let status = Command::new(&py)
        .arg("-B")
        .arg("-X")
        .arg("utf8")
        .arg(&script)
        .arg(&src_dir)
        .arg(&bundle_zip)
        .arg(&version)
        .arg(&meta_path)
        .status()
        .expect("khong chay duoc python de tao backend_bundle.zip");
    if !status.success() {
        panic!("build_bundle.py that bai: {status}");
    }
    let meta = std::fs::read_to_string(&meta_path).expect("doc backend_bundle.meta");
    let mut manifest_sha = String::new();
    let mut src_backend = String::new();
    let mut src_python = String::new();
    for line in meta.lines() {
        if let Some(v) = line.strip_prefix("manifest=") {
            manifest_sha = v.trim().to_string();
        } else if let Some(v) = line.strip_prefix("src_backend=") {
            src_backend = v.trim().to_string();
        } else if let Some(v) = line.strip_prefix("src_python=") {
            src_python = v.trim().to_string();
        }
    }
    if manifest_sha.len() != 64 || src_backend.len() != 64 || src_python.len() != 64 {
        panic!("backend_bundle.meta thieu hash");
    }
    println!("cargo:rustc-env=TOOLBOX_BUNDLE_MANIFEST_SHA256={manifest_sha}");
    println!("cargo:rustc-env=TOOLBOX_SOURCE_BACKEND_SHA256={src_backend}");
    println!("cargo:rustc-env=TOOLBOX_SOURCE_PYTHON_SHA256={src_python}");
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
