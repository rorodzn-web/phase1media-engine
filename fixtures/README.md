# Test fixtures (private repository only)

Portable project bundles (`p1m bundle export`), imported with `p1m bundle import fixtures/<name>`.

- `hormozi-dialed/` is the Premium Reel V2 acceptance edit used by `scripts/cloud_acceptance.sh`.
  - **The footage is third-party** (Alex Hormozi, 8:53–9:23 of a public YouTube training video), used only as
    internal test material for the owner's editing practice.
  - **Do not publish this repository or redistribute the footage.** Remove the fixture if the repository ever
    becomes public.
  - The plate is re-encoded for transport (x264 CRF 18 from the 15 Mb/s original), so cloud renders are
    near-identical to PC renders, not bit-exact.
