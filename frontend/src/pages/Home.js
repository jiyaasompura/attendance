import { Navigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import Dashboard from "./Dashboard";

export default function Home() {
  const { user } = useAuth();
  if (user?.role === "employee") return <Navigate to="/me" replace />;
  return <Dashboard />;
}
