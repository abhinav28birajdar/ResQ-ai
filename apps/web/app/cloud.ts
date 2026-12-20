import { initializeApp, getApps } from "firebase/app";
import {
  GoogleAuthProvider,
  browserSessionPersistence,
  createUserWithEmailAndPassword,
  getAuth,
  sendEmailVerification,
  sendPasswordResetEmail,
  setPersistence,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
} from "firebase/auth";
import { getFirestore, setDoc, doc } from "firebase/firestore";
import {
  getToken,
  initializeAppCheck,
  ReCaptchaV3Provider,
  type AppCheck,
} from "firebase/app-check";
import { save, type Scope, type Lang } from "./core";
let check: AppCheck | undefined;
export function setup() {
  const projectId = process.env.NEXT_PUBLIC_FIREBASE_PROJECT;
  if (
    !projectId ||
    !process.env.NEXT_PUBLIC_FIREBASE_APP_ID ||
    !process.env.NEXT_PUBLIC_FIREBASE_API_KEY
  )
    throw Error("Firebase web configuration unavailable");
  const app =
    getApps()[0] ||
    initializeApp({
      projectId,
      appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID,
      apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY,
      authDomain: projectId + ".firebaseapp.com",
      messagingSenderId: process.env.NEXT_PUBLIC_FIREBASE_SENDER,
    });
  const site = process.env.NEXT_PUBLIC_APP_CHECK_SITE;
  if (site && !check)
    check = initializeAppCheck(app, {
      provider: new ReCaptchaV3Provider(site),
      isTokenAutoRefreshEnabled: true,
    });
  return app;
}
export async function federated(
  mode: string,
  email: string,
  password: string,
  scope: Scope,
  lang: Lang,
) {
  const app = setup(),
    auth = getAuth(app);
  await setPersistence(auth, browserSessionPersistence);
  if (mode === "recover") {
    await sendPasswordResetEmail(auth, email);
    return "Open the password reset link in your email.";
  }
  const result =
    mode === "google"
      ? await signInWithPopup(auth, new GoogleAuthProvider())
      : mode === "register"
        ? await createUserWithEmailAndPassword(auth, email, password)
        : await signInWithEmailAndPassword(auth, email, password);
  if (!result.user.emailVerified) {
    await sendEmailVerification(result.user);
    await signOut(auth);
    return "Open the verification link in your email, then sign in.";
  }
  const res = await fetch("/api/v1/auth/exchange", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(check
        ? { "X-Firebase-AppCheck": (await getToken(check)).token }
        : {}),
    },
    body: JSON.stringify({
      provider: "firebase",
      region: scope.region,
      token: await result.user.getIdToken(true),
    }),
  });
  if (!res.ok) {
    await signOut(auth);
    throw Error("Account exchange unavailable");
  }
  const { user } = await res.json();
  await setDoc(
    doc(getFirestore(app), "preferences", result.user.uid),
    { language: lang, largeText: false, contrast: false },
    { merge: true },
  ).catch(() => {});
  save("region", user.region);
  location.hash = "home";
  location.reload();
  return "";
}
export async function disconnect() {
  await signOut(getAuth(setup()));
}
