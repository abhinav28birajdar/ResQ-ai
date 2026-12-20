import { registerRootComponent } from "expo";
import App from "./App";
if (process.env.EXPO_PUBLIC_FIREBASE === "1") require("./push").background();
registerRootComponent(App);
