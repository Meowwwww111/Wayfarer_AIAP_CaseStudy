import { useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import { Check, ChevronDown, X } from 'lucide-react';
import type { WorkspaceRole } from './types';

const choices: { value: WorkspaceRole; name: string; description: string }[] = [
  { value: 'finance', name: 'Finance officer', description: 'Review claims, inspect documents, and record personal decisions.' },
  { value: 'engineer', name: 'AI Engineer', description: 'Investigate flags, review evaluations, and monitor cost and system health.' },
];

export function WorkspaceSwitcher({ value, onChange, theme }: { value: WorkspaceRole; onChange: (role: WorkspaceRole) => void; theme: 'light' | 'dark' }) {
  const [open, setOpen] = useState(false);
  const current = choices.find(choice => choice.value === value)!;
  return <Dialog.Root open={open} onOpenChange={setOpen}>
    <Dialog.Trigger asChild><button className="workspace-switcher-button" aria-label={`${value === 'finance' ? 'FO' : 'AI'} ${current.name}, switch workspace`}><span className="workspace-avatar">{value === 'finance' ? 'FO' : 'AI'}</span>{' '}<span className="workspace-current-name">{current.name}</span><ChevronDown size={12} /></button></Dialog.Trigger>
    <Dialog.Portal><Dialog.Overlay className="dialog-overlay" /><Dialog.Content className="dialog-content" data-theme={theme}>
      <Dialog.Close className="icon-button dialog-close" aria-label="Close workspace chooser"><X size={17} /></Dialog.Close>
      <Dialog.Title>Choose workspace</Dialog.Title><Dialog.Description>Demo identities for this prototype.</Dialog.Description>
      <div className="workspace-picker-options">{choices.map(choice => <button key={choice.value} className="workspace-option" aria-pressed={value === choice.value} onClick={() => { setOpen(false); onChange(choice.value); }}><span><span className="workspace-option-title">{choice.name}</span><span className="workspace-option-description">{choice.description}</span></span>{value === choice.value && <Check size={16} />}</button>)}</div>
    </Dialog.Content></Dialog.Portal>
  </Dialog.Root>;
}
