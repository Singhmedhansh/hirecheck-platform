import { Logo } from "@/components/Logo";
import { FloatingControls } from "@/components/FloatingControls";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.05fr_1fr]">
      <aside className="hidden flex-col justify-between border-r border-line bg-surface p-12 lg:flex">
        <Logo />
        <div className="max-w-md">
          <p className="text-[34px] leading-[1.1] font-semibold">Verify before you trust.<br /><span className="text-steel">Prepare before you apply.</span></p>
          <p className="mt-4 text-[16px] text-steel">
            Every claim in a job ad is checked against official sources and shown with its evidence. What could not be checked is marked unknown, never guessed.
          </p>
        </div>
        <p className="text-[13px] text-steel">An evidence-first career workspace. Not a guarantee of any job or of any employer.</p>
      </aside>
      <main className="flex items-center justify-center px-5 py-10 sm:px-8">
        <div className="w-full max-w-[26rem]">
          <div className="mb-8 lg:hidden"><Logo /></div>
          {children}
        </div>
      </main>
      <FloatingControls />
    </div>
  );
}
