"use client";

import { AccountPage } from "@/components/guest/account-page";
import { ExampleSkillGap } from "@/components/guest/example-views";
import { SkillGapView } from "@/components/skill-gap/skill-gap-view";

export default function SkillGapPage() {
  return (
    <AccountPage example={<ExampleSkillGap />}>
      {(user) => <SkillGapView key={user.id} />}
    </AccountPage>
  );
}
