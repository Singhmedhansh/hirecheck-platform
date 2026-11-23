"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { api, errorText } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { User } from "@/lib/types";
import { Button, Field, Input, Notice } from "./ui";
import { useQueryClient } from "@tanstack/react-query";

const loginSchema = z.object({ email: z.string().email("Enter a valid email address."), password: z.string().min(1, "Enter your password.") });
const signupSchema = z.object({
  name: z.string().trim().min(1, "Enter your name."),
  email: z.string().email("Enter a valid email address."),
  password: z
    .string()
    .min(10, "Use at least 10 characters.")
    .regex(/[a-z]/, "Include a lowercase letter.")
    .regex(/[A-Z]/, "Include an uppercase letter.")
    .regex(/\d/, "Include a number."),
});

function useRedirectIfSignedIn() {
  const me = useMe();
  const router = useRouter();
  useEffect(() => {
    if (me.data) router.replace(me.data.onboarding_completed_at ? "/dashboard" : "/onboarding");
  }, [me.data, router]);
}

export function LoginForm() {
  useRedirectIfSignedIn();
  const router = useRouter();
  const qc = useQueryClient();
  const [err, setErr] = useState("");
  const f = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema) });
  const submit = f.handleSubmit(async (v) => {
    setErr("");
    try {
      const u = await api.post<User>("/auth/login", v);
      qc.setQueryData(["me"], u);
      router.replace(u.onboarding_completed_at ? "/dashboard" : "/onboarding");
    } catch (e) {
      setErr(errorText(e));
    }
  });
  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {err && <Notice kind="error">{err}</Notice>}
      <Field label="Email" error={f.formState.errors.email?.message}>
        <Input type="email" autoComplete="email" {...f.register("email")} />
      </Field>
      <Field label="Password" error={f.formState.errors.password?.message}>
        <Input type="password" autoComplete="current-password" {...f.register("password")} />
      </Field>
      <Button type="submit" className="w-full" loading={f.formState.isSubmitting}>Sign in</Button>
      <p className="text-center text-sm text-steel">
        New to HireCheck? <Link href="/signup" className="font-medium text-accent underline underline-offset-2">Create an account</Link>
      </p>
    </form>
  );
}

export function SignupForm() {
  useRedirectIfSignedIn();
  const router = useRouter();
  const qc = useQueryClient();
  const [err, setErr] = useState("");
  const f = useForm<z.infer<typeof signupSchema>>({ resolver: zodResolver(signupSchema) });
  const submit = f.handleSubmit(async (v) => {
    setErr("");
    try {
      const u = await api.post<User>("/auth/register", v);
      qc.setQueryData(["me"], u);
      router.replace("/onboarding");
    } catch (e) {
      setErr(errorText(e));
    }
  });
  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {err && <Notice kind="error">{err}</Notice>}
      <Field label="Full name" error={f.formState.errors.name?.message}>
        <Input autoComplete="name" {...f.register("name")} />
      </Field>
      <Field label="Email" error={f.formState.errors.email?.message}>
        <Input type="email" autoComplete="email" {...f.register("email")} />
      </Field>
      <Field label="Password" hint="At least 10 characters with upper and lower case letters and a number." error={f.formState.errors.password?.message}>
        <Input type="password" autoComplete="new-password" {...f.register("password")} />
      </Field>
      <Button type="submit" className="w-full" loading={f.formState.isSubmitting}>Create account</Button>
      <p className="text-center text-xs text-steel">Your profile and resume stay on this installation. HireCheck never asks for your email password.</p>
      <p className="text-center text-sm text-steel">
        Already registered? <Link href="/login" className="font-medium text-accent underline underline-offset-2">Sign in</Link>
      </p>
    </form>
  );
}
