import { Button, GenieChatInput, GenieChatMessageList, useGenieChat } from '@databricks/appkit-ui/react';
import { PageHeader, Section } from '../components/ui';
import { brand } from '../theme';

const EXEC = [
  'What was the fleet physical availability by pit last month?',
  'What is the total unplanned downtime cost in USD per pit?',
  'How many USD could we avoid today if we act on all high-risk alerts?',
  '¿Cuál fue la disponibilidad física por rajo en noviembre 2026?',
];
const PLANNER = [
  'Which 5 haul trucks have the highest failure risk today?',
  'Which trucks have their preventive maintenance overdue by more than 3 days?',
  'What is the PM compliance by pit over the last 8 weeks?',
  'What are the top 3 risk drivers for the truck with the highest risk today?',
];

export function AskGenie() {
  const chat = useGenieChat({ alias: 'default' });
  return (
    <div className="space-y-4 max-w-6xl">
      <PageHeader title="Ask Genie" subtitle="Natural-language questions over the governed gold tables and metric views (Cordillera APM Genie Agent). English or Spanish." />
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Section title="For the VP Operations">
          <div className="flex flex-col gap-2">
            {EXEC.map((q) => <Button key={q} variant="outline" size="sm" className="justify-start text-left whitespace-normal h-auto py-2" onClick={() => chat.sendMessage(q)} disabled={chat.status === 'streaming'}>{q}</Button>)}
          </div>
        </Section>
        <Section title="For maintenance planners">
          <div className="flex flex-col gap-2">
            {PLANNER.map((q) => <Button key={q} variant="outline" size="sm" className="justify-start text-left whitespace-normal h-auto py-2" onClick={() => chat.sendMessage(q)} disabled={chat.status === 'streaming'}>{q}</Button>)}
          </div>
        </Section>
      </div>
      <div className="border rounded-lg overflow-hidden bg-white flex flex-col" style={{ height: 'min(620px, 70vh)' }}>
        <div className="flex-1 overflow-auto">
          <GenieChatMessageList messages={chat.messages} status={chat.status} hasPreviousPage={chat.hasPreviousPage}
            onFetchPreviousPage={chat.fetchPreviousPage} />
        </div>
        <div className="border-t p-2 flex gap-2 items-center">
          <div className="flex-1"><GenieChatInput onSend={chat.sendMessage} disabled={chat.status === 'streaming'} placeholder="Ask about availability, MTBF, downtime cost, risk…" /></div>
          <Button variant="ghost" size="sm" onClick={chat.reset}>New chat</Button>
        </div>
      </div>
      {chat.error && <p role="alert" className="text-sm" style={{ color: brand.critical }}>{chat.error}</p>}
      <p className="text-xs" style={{ color: brand.slate }}>Benchmark: 20 questions with expected SQL — see evidence/10_genie_benchmark.csv. Synthetic data; USD values are simulated assumptions.</p>
    </div>
  );
}
