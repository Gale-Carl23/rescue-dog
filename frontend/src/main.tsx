import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Route, Routes } from "react-router";
import Layout from "./components/Layout";
import "./index.css";
import { AuthProvider } from "./lib/auth";
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage, VerifyEmailPage } from "./pages/Auth";
import MapHome from "./pages/MapHome";
import MyReports from "./pages/MyReports";
import NewReport from "./pages/NewReport";
import ReportDetailPage from "./pages/ReportDetail";
import RescueReviews from "./pages/RescueReviews";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: true } },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<MapHome />} />
              <Route path="report/new" element={<NewReport />} />
              <Route path="reports/:id" element={<ReportDetailPage />} />
              <Route path="my-reports" element={<MyReports />} />
              <Route path="rescue-reviews" element={<RescueReviews />} />
              <Route path="login" element={<LoginPage />} />
              <Route path="register" element={<RegisterPage />} />
              <Route path="verify-email" element={<VerifyEmailPage />} />
              <Route path="forgot-password" element={<ForgotPasswordPage />} />
              <Route path="reset-password" element={<ResetPasswordPage />} />
              <Route
                path="*"
                element={
                  <div className="p-6">
                    Page not found.{" "}
                    <Link to="/" className="font-semibold text-brand-700">
                      Go to the map
                    </Link>
                  </div>
                }
              />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
