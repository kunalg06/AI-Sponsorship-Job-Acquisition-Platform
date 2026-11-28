import { Card } from "@/components/ui/card";

export function Placeholder({ title, phase }: { title: string; phase: string }) {
  return (
    <>
      <h1 className="mb-6 text-xl font-semibold">{title}</h1>
      <Card>
        <p className="text-sm text-muted-foreground">Arrives in {phase}.</p>
      </Card>
    </>
  );
}
