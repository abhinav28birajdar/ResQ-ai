const cloud = process.env.EXPO_PUBLIC_FIREBASE === "1";
const identifier = "org.resqai.drill";
module.exports = {
  name: "ResQ AI",
  slug: "resq-ai",
  version: "1.0.0",
  scheme: "resqdrill",
  userInterfaceStyle: "automatic",
  android: {
    package: identifier,
    allowBackup: false,
    ...(process.env.EXPO_PUBLIC_MAPS_ANDROID
      ? {
          config: {
            googleMaps: { apiKey: process.env.EXPO_PUBLIC_MAPS_ANDROID },
          },
        }
      : {}),
    permissions: [
      "ACCESS_COARSE_LOCATION",
      "ACCESS_FINE_LOCATION",
      "POST_NOTIFICATIONS",
    ],
    ...(cloud ? { googleServicesFile: "./google-services.json" } : {}),
  },
  ios: {
    bundleIdentifier: identifier,
    supportsTablet: true,
    infoPlist: {
      NSLocationWhenInUseUsageDescription:
        "Attach a foreground position to a report only if you choose.",
      NSPhotoLibraryUsageDescription: "Choose an optional report photo.",
      NSMicrophoneUsageDescription: "Record a voice note when requested.",
      UIBackgroundModes: cloud ? ["remote-notification"] : [],
    },
    ...(cloud ? { googleServicesFile: "./GoogleService-Info.plist" } : {}),
  },
  plugins: [
    "expo-secure-store",
    "expo-location",
    "expo-image-picker",
    "expo-audio",
    "expo-notifications",
    [
      "expo-build-properties",
      {
        android: {
          kotlinVersion: "2.4.0",
          usesCleartextTraffic: process.env.RESQ_ANDROID_EMULATOR === "1",
        },
        ios: { useFrameworks: "static" },
      },
    ],
    ...(cloud
      ? [
          "@react-native-firebase/app",
          "@react-native-firebase/auth",
          "@react-native-firebase/messaging",
          "@react-native-firebase/app-check",
        ]
      : []),
  ],
};
