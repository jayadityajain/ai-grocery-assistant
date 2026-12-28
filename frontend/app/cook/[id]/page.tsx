import { Suspense } from "react";
import { Cook } from "@/components/cook";

/** The address says which dish and for how many, which is only known when somebody opens it: hence the Suspense. */
export default function Page() {
  return (
    <Suspense fallback={<main className="grid min-h-dvh place-content-center">One moment…</main>}>
      <Cook />
    </Suspense>
  );
}
