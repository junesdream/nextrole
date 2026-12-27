"use client";

import { ChatPageView } from "@/components/chat/chat-view";
import { AccountPage } from "@/components/guest/account-page";
import { ExampleChat } from "@/components/guest/example-views";

export default function ChatPage() {
  return (
    <AccountPage example={<ExampleChat />}>
      {(user) => <ChatPageView key={user.id} />}
    </AccountPage>
  );
}
