import { useState, type FormEvent } from "react";
import { redirect, useNavigate } from "react-router";
import { api, errorText } from "~/api/client";
import type { Totp } from "~/api/types";
import { AuthPage, Username } from "~/components/AuthPage";
import { TotpSetup } from "~/components/TotpSetup";
import { Button } from "~/ui/Button";
import { CodeInput, FieldError, PasswordInput } from "~/ui/Field";

export async function clientLoader() {
  const { setup_required } = await api.authState();
  if (!setup_required) throw redirect("/login");
}

export default function Setup() {
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState<Totp>();
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const attempt = async (action: () => Promise<void>) => {
    setLoading(true);
    setError(null);
    try {
      await action();
    } catch (error) {
      setError(errorText(error));
      setCode("");
    }
    setLoading(false);
  };

  const start = (event: FormEvent) => {
    event.preventDefault();
    void attempt(async () => setTotp(await api.setupTotp(password)));
  };

  const finish = (code: string) =>
    attempt(async () => {
      await api.setup(password, code);
      await navigate("/", { replace: true });
    });

  if (!totp)
    return (
      <AuthPage title="Welcome to Immich Multi Sync">
        <form className="flex flex-col gap-5" onSubmit={start}>
          <Username />
          <PasswordInput
            label="Choose a password"
            name="password"
            description="At least 10 characters"
            autoComplete="new-password"
            minLength={10}
            maxLength={256}
            autoFocus
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          {error && <FieldError>{error}</FieldError>}
          <Button type="submit" loading={loading}>
            Continue
          </Button>
        </form>
      </AuthPage>
    );

  return (
    <AuthPage title="Protect your login">
      <form
        className="flex flex-col gap-6"
        onSubmit={(event) => {
          event.preventDefault();
          void finish(code);
        }}
      >
        <TotpSetup {...totp} />
        <CodeInput
          label="Code from the app"
          value={code}
          onValueChange={setCode}
          onComplete={(code) => !loading && finish(code)}
        />
        {error && <FieldError>{error}</FieldError>}
        <div className="flex flex-wrap-reverse gap-3 [&>*]:flex-1">
          <Button variant="tonal" color="secondary" onClick={() => setTotp(undefined)}>
            Back
          </Button>
          <Button type="submit" loading={loading}>
            Finish
          </Button>
        </div>
      </form>
    </AuthPage>
  );
}
