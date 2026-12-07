KNOWN ISSUES




## 0.2.0 open items
- **OpenSeaMap offline basemap:** official downloads were assessed first, but no current package with verified Solent-first coverage, package-specific reuse notices and a compatible georeferencing/rendering path was available. Natural Earth remains the offline fallback. Do not bulk-fetch public tiles.
- **Mean wind and gust:** fields can currently appear through different valid-time fallbacks rather than independent overlays. Stage 4 / v0.4.0 will add same-time mean-wind and gust selectors.
- **Observation coverage:** 62103 and 62107 improve Channel/approaches evidence but do not provide a dedicated Solent network. Provider availability and variable completeness vary; missing values remain visible.
- **Live source validation:** automated fixtures pass, but live Marine Institute/NDBC success still requires the trial laptop if the build environment blocks outbound traffic.
- **Target hardware:** ARM64 resource, battery and Expedition coexistence measurements remain Stage 1 acceptance evidence.
