import { Scale } from "lucide-react";
import { Panel, PanelHeader } from "@/components/fg/panel";
import { Empty } from "@/components/fg/states";

export default function PoliciesPage() {
  return (
    <div className="p-2">
      <Panel>
        <PanelHeader title="Policies & Controls" icon={<Scale />} />
        <Empty icon={<Scale />} title="Policy library not built yet"
          detail="The synthetic policy documents and the policy assistant, which answers only from retrieved policy text, are not built yet. Rule configuration is on the Admin page." />
      </Panel>
    </div>
  );
}
