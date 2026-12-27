import { mdiMonitor, mdiWeatherNight, mdiWhiteBalanceSunny } from "@mdi/js";
import { useState, type FormEvent, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { api, errorText } from "~/api/client";
import type { Totp } from "~/api/types";
import { Username } from "~/components/AuthPage";
import { Bee } from "~/components/Bee";
import { Page } from "~/components/Page";
import { TotpSetup } from "~/components/TotpSetup";
import { Version } from "~/components/Version";
import { setBee, useBee } from "~/lib/beeSetting";
import { getTheme, setTheme, type Theme } from "~/lib/theme";
import { Button } from "~/ui/Button";
import { Choices } from "~/ui/Choices";
import { CodeInput, FieldError, PasswordInput } from "~/ui/Field";
import { Modal } from "~/ui/Modal";
import { Switch } from "~/ui/Switch";
import { toast } from "~/ui/Toast";

const themes: { value: Theme; label: string; icon: string }[] = [
  { value: "light", label: "Light", icon: mdiWhiteBalanceSunny },
  { value: "dark", label: "Dark", icon: mdiWeatherNight },
  { value: "system", label: "System", icon: mdiMonitor }
];

export default function Settings() {
  const navigate = useNavigate();
  const [theme, setCurrentTheme] = useState(getTheme);
  const bee = useBee();
  const [open, setOpen] = useState<"password" | "totp" | null>(null);
  const close = () => setOpen(null);

  const signOut = async () => {
    try {
      await api.logout();
      navigate("/login", { replace: true });
    } catch (error) {
      toast.error(errorText(error));
    }
  };

  return (
    <Page title="Settings" width="max-w-3xl" back="/">
      <div className="divide-y">
        <Row title="Appearance">
          <Choices
            label="Appearance"
            value={theme}
            options={themes}
            onValueChange={(theme) => {
              setTheme(theme);
              setCurrentTheme(theme);
            }}
            className="grid w-full grid-cols-3 sm:flex sm:w-auto [&>*]:px-3"
          />
        </Row>
        <section className="relative py-5">
          <Switch label="Bee" checked={bee} onCheckedChange={setBee} />
          <Bee mood={bee ? "flying" : "sleeping"} className="absolute end-22 top-4" />
        </section>
        <Row title="Password">
          <Button variant="tonal" onClick={() => setOpen("password")}>
            Change password
          </Button>
        </Row>
        <Row title="Authenticator app">
          <Button variant="tonal" onClick={() => setOpen("totp")}>
            Replace
          </Button>
        </Row>
        <Row title="This device">
          <Button variant="tonal" color="danger" onClick={signOut}>
            Sign out
          </Button>
        </Row>
      </div>
      <Version className="mt-3 sidebar:hidden" />
      <Modal open={open === "password"} onOpenChange={close} title="Change password">
        <PasswordForm onDone={close} />
      </Modal>
      <Modal open={open === "totp"} onOpenChange={close} title="Replace the authenticator">
        <TotpForm onDone={close} />
      </Modal>
    </Page>
  );
}

const Row = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 py-5 first:pt-0">
    <h2 className="font-medium">{title}</h2>
    {children}
  </section>
);

function useSubmit(action: () => Promise<void>, onError: () => void) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await action();
    } catch (error) {
      setError(errorText(error));
      onError();
    }
    setLoading(false);
  };
  return { loading, error, submit };
}

function PasswordForm({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [next, setNext] = useState("");
  const [code, setCode] = useState("");
  const { loading, error, submit } = useSubmit(
    async () => {
      await api.changePassword({ password, code, new_password: next });
      toast.success("The new password is active and other devices are signed out");
      onDone();
    },
    () => setCode("")
  );
  return (
    <form className="flex flex-col gap-5" onSubmit={submit}>
      <Username />
      <PasswordInput
        label="Current password"
        autoComplete="current-password"
        required
        value={password}
        onChange={(event) => setPassword(event.target.value)}
      />
      <PasswordInput
        label="New password"
        description="At least 10 characters"
        autoComplete="new-password"
        minLength={10}
        maxLength={256}
        required
        value={next}
        onChange={(event) => setNext(event.target.value)}
      />
      <CodeInput label="Code from your authenticator app" value={code} onValueChange={setCode} />
      {error && <FieldError>{error}</FieldError>}
      <Button type="submit" loading={loading}>
        Change password
      </Button>
    </form>
  );
}

function TotpForm({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [totp, setTotp] = useState<Totp>();
  const { loading, error, submit } = useSubmit(
    async () => {
      if (!totp) {
        setTotp(await api.replaceTotp(password, code));
        setCode("");
        return;
      }
      await api.confirmTotp(code);
      toast.success("The new authenticator is active");
      onDone();
    },
    () => setCode("")
  );
  return (
    <form className="flex flex-col gap-5" onSubmit={submit}>
      <Username />
      {totp ? (
        <>
          <TotpSetup {...totp} />
          <CodeInput key="new" label="Code from the new app" value={code} onValueChange={setCode} />
        </>
      ) : (
        <>
          <PasswordInput
            label="Password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          <CodeInput key="old" label="Current code" value={code} onValueChange={setCode} />
        </>
      )}
      {error && <FieldError>{error}</FieldError>}
      <Button type="submit" loading={loading}>
        {totp ? "Use the new app" : "Continue"}
      </Button>
    </form>
  );
}
