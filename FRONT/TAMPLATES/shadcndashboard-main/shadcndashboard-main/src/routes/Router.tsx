import { lazy } from "react";
import { createBrowserRouter, Navigate } from "react-router";
import Loadable from "../layouts/full/shared/loadable/Loadable";

const FullLayout = Loadable(lazy(() => import("../layouts/full/FullLayout")));
const AnoiDashboard = Loadable(lazy(() => import("../views/dashboards/modern")));
const routes = ["/", "/mapa", "/locais", "/locais/:slug", "/series", "/contexto", "/prioridade", "/equilibrio", "/ficha"];
const router = createBrowserRouter([
  {
    path: "/",
    element: <FullLayout />,
    children: [
      ...routes.map((path) => ({ path, element: <AnoiDashboard /> })),
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

export default router;
