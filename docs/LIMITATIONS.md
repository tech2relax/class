# Known Limitations

This list is intentionally explicit. Nothing here should be read as a claim
that a limitation does not exist.

## Runtime / platform

1. **Windows only.** The portable executable targets Windows 10/11 64-bit.
   `app.py` and the core services run on other platforms for development and
   tests, but the shipping UI depends on Microsoft Edge WebView2.
2. **WebView2 Runtime required.** If it is missing the app cannot render its
   UI. Evergreen Runtime is recommended; Fixed Version is only for offline /
   locked-down machines.
3. **Unsigned builds.** Unless a code-signing certificate is configured, the
   EXE is unsigned and SmartScreen may warn on first run.
4. **No admin rights needed, but** writing beside the executable requires that
   folder to be writable. Otherwise the app falls back to a user folder.

## Safety / correctness

5. **Secret scanning is heuristic.** It finds common Supabase, Firebase, GAS,
   AWS and generic secret patterns. It cannot prove that an unusual secret is
   safe, and it never uploads anything to check remotely.
6. **Merge is proposal-based, not a full three-way merge.** It is designed to
   protect original source, not to solve arbitrary semantic conflicts. Complex
   rewrites still require human review of each proposal.
7. **CSS merge appends override blocks** rather than rewriting rules. Later
   rules win by cascade order; specificity conflicts can still occur.
8. **Service-worker replacement is intentionally difficult.** It requires a
   separate approval and is a generated cache-first worker, not an analysis of
   the existing worker's custom logic.
9. **Client-side PIN / copy restriction is not security.** It is a convenience
   lock and is labelled as such in the UI and generated code.
10. **Device-size preview is a simulation.** It is not a real iOS Safari or
    Android WebView test; layout, touch behaviour and browser engine
    differences are not reproduced.
11. **External links are not fetched.** Offline operation means external
    references are listed, not verified.

## Publishing / Git

12. **Git is optional** and must already be installed and configured. The app
    never stores tokens or passwords; it uses your existing Git/SSH setup.
13. **Push is destructive-ish and irreversible** without remote safeguards.
    The app shows branch/change status, requires a backup and explicit
    confirmation, but it cannot undo a push.
14. **GitHub Pages subpath handling** is based on the base path you configure;
    wrong values can still produce broken absolute links.

## Data

15. **Backups live under `VPK_Studio_Data`** by default. Move that folder with
    the executable if you relocate it, or profiles/backups will not follow.
16. **Very large projects** scan fine, but the UI renders tables in the
    browser; extremely large inventories may be slow to display.
