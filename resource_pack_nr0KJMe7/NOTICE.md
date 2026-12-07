# Source attribution

This is an independent NetEase ModSDK adaptation of selected Java JEI designs.
It is not an official JEI release and cannot load Java JEI plugins.

Upstream: mezz/JustEnoughItems, Minecraft 1.20.1 branch.
Frozen commit: 80f4b64c27e136db5bed9ff4ea95e20bfd418c6a.
Copyright (c) 2014-2015 mezz. MIT license: LICENSE_JEI.txt.

The Python registration/query/search and browsing flow are independently
implemented against the public upstream design. Platform bootstrap, transport,
JSON UI and SDK adaptation are new NetEase implementations. No Java binaries,
JVM dependencies or Farmer's Delight code are bundled. Original JEI GUI PNGs
under textures/ui/rv_jei are copied unchanged from the frozen commit under MIT.
Their exact source URLs and hashes are in source-project reference/jei-ui/sources.json.
Native UI textures and item icons are resolved from the game at runtime.

The source project records immutable references in upstream.lock.json and
sdk.lock.json. The reference directory is for source review and is excluded
from the runtime packs. Advanced Java JEI behavior is tracked in
source-project docs/PORT_MATRIX.md; P0-P2 do not cover the full JEI feature set.
