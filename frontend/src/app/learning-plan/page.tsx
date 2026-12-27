"use client";

import { AccountPage } from "@/components/guest/account-page";
import { ExampleLearningPlan } from "@/components/guest/example-views";
import { LearningPlanView } from "@/components/learning-plan/plan-view";

export default function LearningPlanPage() {
  return (
    <AccountPage example={<ExampleLearningPlan />}>
      {(user) => <LearningPlanView key={user.id} />}
    </AccountPage>
  );
}
