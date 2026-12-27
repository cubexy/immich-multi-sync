import { useRef, useState, type FormEvent } from "react";
import { redirect, useNavigate, useSearchParams } from "react-router";
import { api, errorText } from "~/api/client";
import { AuthPage, Username } from "~/components/AuthPage";
import { safeNext } from "~/lib/next";
import { Button } from "~/ui/Button";
import { CodeInput, FieldError, PasswordInput } from "~/ui/Field";
import type { Route } from "./+types/login";

export async function clientLoader({ request }: Route.ClientLoaderArgs) {
  const { setup_required, authenticated } = await api.authState();
  if (setup_required) throw redirect("/setup");
  if (authenticated) throw redirect(safeNext(new URL(request.url).searchParams, "/"));
}

export default function Login() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const codeField = useRef<HTMLInputElement>(null);
  const form = useRef<HTMLFormElement>(null);

  const login = async (code: string) => {
    setLoading(true);
    setError(null);
    try {
      await api.login(form.current!.password.value, code);
      navigate(safeNext(params, "/"), { replace: true });
    } catch (error) {
      setError(errorText(error));
      setCode("");
      setLoading(false);
      codeField.current?.focus();
    }
  };

  return (
    <AuthPage title="Sign in to Immich Multi Sync">
      <form
        ref={form}
        className="flex flex-col gap-5"
        onSubmit={(event: FormEvent) => {
          event.preventDefault();
          void login(code);
        }}
      >
        <Username />
        <PasswordInput
          label="Password"
          name="password"
          autoComplete="current-password"
          autoFocus
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <CodeInput
          ref={codeField}
          label="Code from your authenticator app"
          value={code}
          onValueChange={setCode}
          onComplete={(code) => password && !loading && login(code)}
        />
        {error && <FieldError>{error}</FieldError>}
        <Button type="submit" loading={loading}>
          Sign in
        </Button>
      </form>
    </AuthPage>
  );
}
