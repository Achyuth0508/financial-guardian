"use client";
import { ModelEvaluation } from "@/components/intelligence/model-evaluation";
import { TransactionExplorer } from "@/components/intelligence/transaction-explorer";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const TAB = "h-full rounded-none px-3 text-[12px] data-[state=active]:bg-info/10 data-[state=active]:text-text-strong data-[state=active]:shadow-[inset_0_-2px_0_0_var(--color-accent)]";

export default function IntelligencePage() {
  return (
    <div className="p-2">
      <Tabs defaultValue="transactions" className="gap-2">
        <TabsList className="h-8 rounded-none border border-line bg-panel p-0">
          <TabsTrigger value="transactions" className={TAB}>Transactions</TabsTrigger>
          <TabsTrigger value="model" className={TAB}>Model Evaluation</TabsTrigger>
        </TabsList>
        <TabsContent value="transactions"><TransactionExplorer /></TabsContent>
        <TabsContent value="model"><ModelEvaluation /></TabsContent>
      </Tabs>
    </div>
  );
}
