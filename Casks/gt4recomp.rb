# Homebrew cask for GT4Recomp for Mac (this repository is its own tap):
#   brew tap vgs499p/gt4-recomp-mac https://github.com/vgs499p/gt4-recomp-mac
#   brew install --cask gt4recomp
# Bring your own Gran Turismo 4 (USA) v2.00 disc image (and optionally a Spec II 1.10 image); the app never includes them.
cask "gt4recomp" do
  version "1.3.0-mac.2"
  sha256 "8327cb16a2ef159d2121371195e3f1e28ad4424b99e2777cc93a2f22d46c3f0f"

  url "https://github.com/vgs499p/gt4-recomp-mac/releases/download/v#{version}/GT4Recomp-#{version}-macos-arm64.zip"
  name "GT4Recomp"
  desc "Static recompilation of Gran Turismo 4 (bring your own disc image)"
  homepage "https://github.com/vgs499p/gt4-recomp-mac"

  depends_on arch: :arm64
  depends_on macos: :sonoma

  app "GT4Recomp.app"

  # The app is signed ad hoc, not notarized: without this, macOS refuses to open it until it is allowed in
  # System Settings > Privacy & Security.
  postflight_steps do
    run "/usr/bin/xattr", args: ["-dr", "com.apple.quarantine", "{{appdir}}/GT4Recomp.app"],
                          writable_paths: ["GT4Recomp.app"], writable_base: :appdir
  end

  zap trash: "~/Library/Application Support/GT4Recomp"
end
