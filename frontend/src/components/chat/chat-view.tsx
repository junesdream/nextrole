"use client";

import Link from "next/link";

import { Composer } from "@/components/chat/composer";
import { AssistantMessage, UserMessage } from "@/components/chat/message";
import { useChat } from "@/components/chat/use-chat";
import { LiveProgress } from "@/components/progress/live-progress";
import { Button } from "@/components/ui/button";
import { EXAMPLE_QUESTIONS } from "@/lib/examples";
import { chatLabel, chatLine } from "@/lib/progress";

export function ChatPageView() {
  const { chat, setChat, pending, progress, busy, error, send, clear, download } = useChat();
  const messages = chat?.messages ?? [];

  return (
    <div className="w-full max-w-2xl space-y-6 text-sm">
      <div>
        <Link href="/" className="text-primary hover:underline">
          ← Back to overview
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">Chat</h1>
        <p className="mt-1 text-muted-foreground">
          {chat?.target_role && `Target role: ${chat.target_role}. `}
          Your messages and profile are sent to the LLM (via OpenRouter). The
          chat is saved in your account until you clear it.
        </p>
      </div>

      {!chat && !error && <p className="text-muted-foreground">Loading…</p>}
      {chat && !chat.ready && (
        <p>
          You need a saved target role and your CV or skills first.{" "}
          <Link href="/profile" className="text-primary underline">
            Set up your profile
          </Link>
          .
        </p>
      )}

      {messages.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={busy} onClick={clear}>
            Clear chat
          </Button>
          <Button variant="outline" disabled={busy} onClick={() => download("json")}>
            Export chat (JSON)
          </Button>
          <Button variant="outline" disabled={busy} onClick={() => download("md")}>
            Export chat (Markdown)
          </Button>
        </div>
      )}

      <div className="space-y-4">
        {messages.map((message, i) =>
          message.role === "user" ? (
            <UserMessage key={i} content={message.content} />
          ) : (
            <AssistantMessage
              key={i}
              message={message}
              configured={chat!.github_configured}
              onChange={setChat}
              busy={busy}
              onRetry={i === messages.length - 1 ? () => send(messages[i - 1].content) : null}
            />
          ),
        )}
        {pending !== null && <UserMessage content={pending} />}
      </div>

      {pending !== null && (
        <LiveProgress progress={progress} label={chatLabel(progress)} line={chatLine} />
      )}
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}

      {chat?.ready && messages.length === 0 && pending === null && (
        <div className="space-y-2">
          <p className="font-medium">Try one of these:</p>
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_QUESTIONS.map((example) => (
              <Button key={example} variant="outline" disabled={busy} onClick={() => send(example)}>
                {example}
              </Button>
            ))}
          </div>
        </div>
      )}
      {chat?.ready && <Composer busy={busy} onSend={send} />}
    </div>
  );
}
