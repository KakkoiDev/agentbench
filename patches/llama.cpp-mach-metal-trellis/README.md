# Metal kernels for llama.cpp-mach's trellis ops (Majorana-1 on Apple Silicon)

Our commits on branch `metal-trellis` of `~/Code/llama.cpp-mach`, a clone of
[SyzygyResearch/llama.cpp-mach](https://github.com/SyzygyResearch/llama.cpp-mach) at 78a537e. Kept here because that
clone's only remote is SyzygyResearch's (offering them upstream waits for the owner).

    cd ~/Code/llama.cpp-mach && git checkout -b metal-trellis 78a537e && git am ~/Code/colibri-poc/patches/llama.cpp-mach-metal-trellis/*.patch

Write-up: [docs/majorana-1-on-mac.md](../../docs/majorana-1-on-mac.md).
