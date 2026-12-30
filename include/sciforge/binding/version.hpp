// The SciForge release these headers come from: a binding can say which it was built with, and refuse one too old
// for it. `make release-bump` writes the numbers, and `make version-check` compares them with sciforge-build's.
#ifndef SCIFORGE_BINDING_VERSION_HPP
#define SCIFORGE_BINDING_VERSION_HPP

#define SCIFORGE_VERSION_YEAR   2026
#define SCIFORGE_VERSION_MONTH  12
#define SCIFORGE_VERSION_PATCH  1
#define SCIFORGE_VERSION_STRING "2026.12.1"
// One integer that orders the releases: YEAR * 100000 + MONTH * 1000 + PATCH.
#define SCIFORGE_VERSION (SCIFORGE_VERSION_YEAR * 100000 + SCIFORGE_VERSION_MONTH * 1000 + SCIFORGE_VERSION_PATCH)

#endif // SCIFORGE_BINDING_VERSION_HPP
