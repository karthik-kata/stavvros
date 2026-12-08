/** Every term the UI uses, explained once. The Help panel and the clickable labels both read from here. */
import type { DriftState, Severity } from './types';

export interface Entry { name: string; text: string }

export const SEVERITY_TERMS: Record<Severity, Entry> = {
  critical: { name: 'Critical', text: 'Something is failing now, such as one service calling another in a way that cannot work.' },
  high: { name: 'High', text: 'A promise people rely on is broken: a policy, a product rule, or an API that clients use.' },
  medium: { name: 'Medium', text: 'Wrong and likely to mislead or cause a fault, with a narrower effect.' },
  low: { name: 'Low', text: 'Worth tidying. Nothing breaks today.' },
};

export const CERTAINTY_TERMS: Entry[] = [
  { name: 'Exact check', text: 'The code alone settles it, such as whether a route exists. No AI is involved.' },
  { name: 'Interpreted, verify it', text: 'Stavvros had to interpret a written sentence, so it can be wrong. Open Evidence and compare the two.' },
];

export const RISK_TERMS: Record<'high' | 'elevated' | 'low', Entry> = {
  high: { name: 'High risk', text: 'Scores 55 or more out of 100. Points come from fixed rules, such as touching money or logins, or other services depending on it.' },
  elevated: { name: 'Elevated risk', text: 'Scores 35 to 54 out of 100. Risk only orders drifts that share a severity. It never hides one.' },
  low: { name: 'Low risk', text: 'Scores under 35 out of 100. Few of the warning signs apply.' },
};

export const STATE_TERMS: Record<DriftState, string> = {
  open: 'Nobody has said yet which side is right.',
  change_drafted: 'A fix is written but has not been sent to anyone.',
  in_review: 'A fix is waiting for its reviewer to approve it.',
  issue_open: 'The doc is right, and the owning team has an issue to change the code.',
  resolved: 'The fix was applied and the scan no longer finds the drift.',
  dismissed: 'The drift is real, but someone accepted it and gave a reason.',
  disputed: 'Someone says Stavvros got this wrong. It stays open until a tech lead checks.',
  invalid: 'A tech lead agreed that Stavvros got this wrong.',
};

export const KIND_TERMS: Record<string, Entry> = {
  rule_mismatch: { name: 'Rule differs', text: 'A doc states a limit or behaviour, and the code does something else.' },
  endpoint_changed: { name: 'Route renamed', text: 'A documented route is gone, and a very similar one exists.' },
  endpoint_missing: { name: 'Route missing', text: 'A documented route does not exist in the code.' },
  status_changed: { name: 'Status code differs', text: 'A route answers with a different status code than documented.' },
  fields_changed: { name: 'Response fields differ', text: 'The documented response fields are not the ones the code returns.' },
  enum_changed: { name: 'Allowed values differ', text: 'The list of possible values in the doc is not the list in the code.' },
  undocumented_route: { name: 'Undocumented route', text: 'The code offers a route that no doc mentions.' },
  broken_call: { name: 'Broken call', text: 'One service calls a route that the other service does not have.' },
  request_mismatch: { name: 'Outdated request', text: 'A call leaves out something the other service requires, or sends a field it does not know.' },
  response_mismatch: { name: 'Outdated response use', text: 'A caller reads a field that the other service no longer returns.' },
  deprecated_call: { name: 'Deprecated call', text: 'A call uses a route its owners have marked for removal.' },
  event_not_produced: { name: 'Event never published', text: 'A doc says an event is sent, and no code sends it.' },
  event_not_consumed: { name: 'Event never handled', text: 'A doc says a service reacts to an event, and it has no listener.' },
  event_no_publisher: { name: 'Listener without a sender', text: 'Code waits for an event that no service publishes.' },
  event_payload_mismatch: { name: 'Event contents differ', text: 'A listener reads a field that the publisher does not put in the event.' },
};

export const ACTION_TERMS: Entry[] = [
  { name: 'Drift', text: 'A place where two things that should agree no longer do: a document and the code, or one service and another.' },
  { name: 'Claim', text: 'One checkable statement found in a document, such as a time limit.' },
  { name: 'Dismiss', text: 'The drift is real, but you accept it. You give a reason.' },
  { name: 'This is wrong', text: 'Stavvros made a mistake. A tech lead confirms or rejects your report.' },
];

export const WHO_TERMS: Record<'AST' | 'Parser' | 'LLM', string> = {
  AST: 'Read straight from the code’s structure. Nothing is run, and nothing is guessed.',
  Parser: 'Read from a table or list with a fixed shape.',
  LLM: 'Done by the language model, or by the offline stand-in when no AI key is set.',
};
