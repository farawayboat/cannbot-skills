import React from "react";
import ReactDOM from "react-dom/client";
import { Provider } from "react-redux";
import { PersistGate } from "redux-persist/integration/react";
import App from "./App";
import CustomPostHogProvider from "./hooks/CustomPostHogProvider";
import "./i18n/config";
import "./index.css";
import { persistor, store } from "./redux/store";

const MIN_SKELETON_TIME = 400;
const startTime = Date.now();

const hideSkeleton = () => {
  const elapsed = Date.now() - startTime;
  const remaining = Math.max(0, MIN_SKELETON_TIME - elapsed);

  setTimeout(() => {
    const skel = document.getElementById("skel");
    if (skel) {
      skel.classList.add("hidden");
      setTimeout(() => skel.remove(), 300);
    }
  }, remaining);
};

(async () => {
  ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
    <React.StrictMode>
      <Provider store={store}>
        <PersistGate
          loading={null}
          persistor={persistor}
          onBeforeLift={() => {
            requestAnimationFrame(() => requestAnimationFrame(hideSkeleton));
          }}
        >
          <CustomPostHogProvider>
            <App />
          </CustomPostHogProvider>
        </PersistGate>
      </Provider>
    </React.StrictMode>,
  );
})();
