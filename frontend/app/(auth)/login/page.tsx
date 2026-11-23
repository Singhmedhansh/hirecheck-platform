import type { Metadata } from "next";
import { LoginForm } from "@/components/AuthForms";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <>
      <h1 className="text-[28px] font-semibold">Welcome back</h1>
      <p className="mt-1 mb-6 text-steel">Sign in to your workspace.</p>
      <LoginForm />
    </>
  );
}
