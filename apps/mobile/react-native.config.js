// Native Firebase packages initialize before JavaScript loads. Self-hosted
// development clients must omit them unless a real Firebase app was selected.
const modules = ["app", "app-check", "auth", "firestore", "messaging"];
module.exports = {
  dependencies:
    process.env.EXPO_PUBLIC_FIREBASE === "1"
      ? {}
      : Object.fromEntries(
          modules.map((name) => [
            "@react-native-firebase/" + name,
            { platforms: { android: null, ios: null } },
          ]),
        ),
};
