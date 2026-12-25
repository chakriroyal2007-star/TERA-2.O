import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, queryClient, type User } from "./api";
import { ErrorBox, Loading, PageHead, Panel } from "./components";
import { TrackingRecoveryPanel } from "./TrackingShare";

export function CitizenHome() {
  return (
    <>
      <PageHead eyebrow="Citizen workspace" title="Your TERA workspace">
        Report an emergency or return to a case you saved to your account.
      </PageHead>
      <Panel title="Reports and account">
        <ul>
          <li><Link to="/report">Report an emergency</Link></li>
          <li><Link to="/app/citizen/incidents">Find saved cases</Link></li>
          <li><Link to="/track">Use a private tracking link</Link></li>
          <li><Link to="/app/citizen/complaints">Submit or review a service complaint</Link></li>
          <li><Link to="/app/citizen/profile">Edit your profile</Link></li>
          <li><Link to="/app/citizen/emergency-contacts">Manage emergency contacts</Link></li>
          <li><Link to="/app/citizen/health-profile">Manage your emergency health profile</Link></li>
        </ul>
      </Panel>
    </>
  );
}

export function CitizenIncidents() {
  return (
    <>
      <PageHead eyebrow="Citizen workspace" title="Saved cases">
        Cases appear here after you save them from their private tracking page.
      </PageHead>
      <TrackingRecoveryPanel initiallyOpen shareContacts />
    </>
  );
}

type Profile = { name: string; email: string; phone: string | null; verified: boolean };

export function CitizenProfile({ user }: { user: User }) {
  const profile = useQuery({
    queryKey: ["account-profile", user.id],
    queryFn: () => api<Profile>("/auth/profile"),
    gcTime: 0,
  });
  return (
    <>
      <PageHead eyebrow="Citizen workspace" title="Your profile" />
      {profile.isLoading && <Loading />}
      <ErrorBox error={profile.error} />
      {profile.data && !profile.isError && <ProfileForm key={user.id} userId={user.id} profile={profile.data} />}
    </>
  );
}

function ProfileForm({ userId, profile }: { userId: string; profile: Profile }) {
  const [name, setName] = useState(profile.name);
  const [phone, setPhone] = useState(profile.phone ?? "");
  const update = useMutation({
    mutationFn: () => api<Profile>("/auth/profile", "POST", { name: name.trim(), phone: phone.trim() || null }),
    onSuccess: (result) => {
      setName(result.name);
      setPhone(result.phone ?? "");
      queryClient.setQueryData(["account-profile", userId], result);
      queryClient.setQueryData<User>(["me"], (current) => current?.id === userId ? { ...current, name: result.name } : current);
    },
  });
  return (
    <Panel title="Contact details">
      <form className="data-form" onSubmit={(event) => {
        event.preventDefault();
        if (!update.isPending && name.trim().length >= 2) update.mutate();
      }}>
        <label>Full name
          <input autoComplete="name" value={name} minLength={2} maxLength={160} required disabled={update.isPending}
            onChange={(event) => { setName(event.target.value); update.reset(); }} />
        </label>
        <label>Email address
          <input type="email" value={profile.email} readOnly />
        </label>
        {!profile.verified && <Link to="/verify" state={{ email: profile.email }}>Verify email</Link>}
        <label>Phone number (optional)
          <input type="tel" autoComplete="tel" value={phone} maxLength={40} disabled={update.isPending}
            onChange={(event) => { setPhone(event.target.value); update.reset(); }} />
        </label>
        <button className="primary" disabled={update.isPending || name.trim().length < 2}>Save profile</button>
        {update.isSuccess && <p role="status">Profile saved.</p>}
        <ErrorBox error={update.error} />
      </form>
      <p><Link to="/app/account">Manage sign-in security</Link></p>
    </Panel>
  );
}
