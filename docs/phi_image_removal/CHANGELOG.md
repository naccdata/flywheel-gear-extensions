# Changelog

All notable changes to this gear are documented in this file.

## 0.0.2
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 0.0.1

* Initial version
* Adds this CHANGELOG
* Implements PHI image removal: for a `PHI-Confirmed` input file, captures the file's details into a
  JSON tombstone, uploads the tombstone (original base name with a `.json` extension) into the same
  acquisition, tags it `PHI-Tombstone`, and deletes the original image
* Orders the actions so the image is never deleted without a tagged tombstone already in place
* No-ops when the confirming tag is absent or a tombstone already exists; all changes are `dry_run`-aware
