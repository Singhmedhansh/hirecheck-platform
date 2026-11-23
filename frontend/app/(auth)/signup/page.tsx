import type { Metadata } from "next";
import { SignupForm } from "@/components/AuthForms";

export const metadata: Metadata = { title: "Create account" };

export default function SignupPage() {
  return (
    <>
      <h1 className="text-[28px] font-semibold">Create your account</h1>
      <p className="mt-1 mb-6 text-steel">Set up your profile once, then verify, prepare and track every application.</p>
      <SignupForm />
    </>
  );
}
