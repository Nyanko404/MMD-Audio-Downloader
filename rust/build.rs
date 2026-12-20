use std::path::Path;

fn main() {
    println!("cargo:rerun-if-changed=../assets/app_icon.ico");
    #[cfg(target_os = "windows")]
    {
        if Path::new("../assets/app_icon.ico").exists() {
            winresource::WindowsResource::new()
                .set_icon("../assets/app_icon.ico")
                .compile()
                .expect("Failed to compile Windows icon resource");
        }
    }
}
