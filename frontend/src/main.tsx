import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link, RouterProvider } from "react-router-dom";
import "./index.css";
import { CurrencyProvider } from "./lib/currency";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import Estimator from "./pages/Estimator";
import Explorer from "./pages/Explorer";
import Risk from "./pages/Risk";
import About from "./pages/About";

function NotFound() {
  return (
    <div className="mx-auto max-w-[1320px] px-5 py-24 md:px-8">
      <h1 className="font-display text-5xl">Page not found</h1>
      <Link to="/" className="mt-6 inline-block font-semibold underline">Back to the homepage</Link>
    </div>
  );
}

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <Home /> },
      { path: "/estimator", element: <Estimator /> },
      { path: "/explorer", element: <Explorer /> },
      { path: "/risk", element: <Risk /> },
      { path: "/about", element: <About /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <CurrencyProvider>
      <RouterProvider router={router} />
    </CurrencyProvider>
  </StrictMode>,
);
