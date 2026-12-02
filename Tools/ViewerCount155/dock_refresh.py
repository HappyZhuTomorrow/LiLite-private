"""Keep the native tab bar's current minimize policy during a SystemRefreshBridge refresh."""

# Build 80's optional TabBarMinimizeHold sets .never on the UITabBarController.
# It schedules an unconditional restoration of a saved value 0.8s after refresh
# completion. A second refresh can save .never and write it back last. Take
# the initializer's existing nil path so UIKit and SwiftUI retain ownership.
DOCK_REFRESH = (
    (0x94EAFC, "a0050034", "2d000014"),  # cbz w0, noHold -> b noHold
)
