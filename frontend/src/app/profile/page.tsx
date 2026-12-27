"use client";

import { AccountPage } from "@/components/guest/account-page";
import { ExampleProfile } from "@/components/guest/example-views";
import { ProfileForm } from "@/components/profile/profile-form";

export default function ProfilePage() {
  return (
    <AccountPage example={<ExampleProfile />}>
      {(user) => <ProfileForm key={user.id} />}
    </AccountPage>
  );
}
