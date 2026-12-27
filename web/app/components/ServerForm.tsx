import {
  mdiAccountPlusOutline,
  mdiAlertCircle,
  mdiCheckCircle,
  mdiChevronDown,
  mdiKeyVariant,
  mdiOpenInNew,
  mdiShareVariantOutline
} from "@mdi/js";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api, errorText } from "~/api/client";
import type { Server, ServerCheck } from "~/api/types";
import { permissions } from "~/lib/permissions";
import { host } from "~/lib/text";
import { Button, externalButton, ExternalLink } from "~/ui/Button";
import { FieldError, Input, PasswordInput } from "~/ui/Field";
import { Icon } from "~/ui/Icon";
import { Spinner } from "~/ui/Spinner";
import { textColor } from "~/ui/styles";
import { CopyButton } from "./CopyButton";
import { LeaveGuard } from "./LeaveGuard";

type Values = { name: string; url: string; api_key: string };

type Props = {
  server?: Server;
  initialUrl?: string;
  submitText: string;
  onSubmit: (values: Values) => Promise<void>;
};

type Test = { key: string; result?: ServerCheck; error?: string };

// album links and missing schemes are fine too
function origin(address: string) {
  try {
    const text = address.trim();
    const url = new URL(/^https?:\/\//i.test(text) ? text : `https://${text}`);
    return /[.:]|^localhost$/.test(url.host) ? url.origin : null;
  } catch {
    return null;
  }
}

export function ServerForm({ server, initialUrl = "", submitText, onSubmit }: Props) {
  const [url, setUrl] = useState(server?.url ?? initialUrl);
  const [apiKey, setApiKey] = useState("");
  const [typedName, setTypedName] = useState(server?.name);
  const [attempt, setAttempt] = useState(0);
  const [test, setTest] = useState<Test>();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const saved = useRef(false);

  const base = origin(url);
  const name = typedName ?? (base ? host(base) : "");
  const key = base && apiKey.trim() ? `${url.trim()} ${apiKey.trim()} ${attempt}` : "";
  const current = test?.key === key ? test : undefined;
  const needsKey = !server || base !== origin(server.url);
  const dirty = !!apiKey || url !== (server?.url ?? initialUrl) || typedName !== server?.name;
  const ready = current?.result && !current.result.missing_permissions.length;

  useEffect(() => {
    if (!key) return;
    const abort = new AbortController();
    const timer = setTimeout(
      () =>
        api.checkServer(url.trim(), apiKey.trim(), abort.signal).then(
          (result) => setTest({ key, result }),
          (error) => !abort.signal.aborted && setTest({ key, error: errorText(error) })
        ),
      500
    );
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [key]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      saved.current = true;
      await onSubmit({ name: name.trim(), url: url.trim(), api_key: apiKey.trim() });
    } catch (error) {
      saved.current = false;
      setError(errorText(error));
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-8" autoComplete="off">
      <Input
        label="Address of the server"
        type="text"
        inputMode="url"
        autoCapitalize="off"
        autoCorrect="off"
        spellCheck={false}
        placeholder="https://photos.example.com"
        required
        value={url}
        onChange={(event) => setUrl(event.target.value)}
      />

      {server ? (
        <details className="group -my-3">
          <summary className="flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 rounded-lg font-medium text-primary outline-primary focus-visible:outline-2 [&::-webkit-details-marker]:hidden">
            How to get a new API key
            <Icon icon={mdiChevronDown} size="1.5rem" className="transition-transform group-open:rotate-180" />
          </summary>
          <div className="py-3">
            <Guide base={base} />
          </div>
        </details>
      ) : (
        <Guide base={base} />
      )}

      <div className="flex flex-col gap-3">
        <PasswordInput
          label="API key"
          name="api-key"
          autoComplete="off"
          required={needsKey}
          placeholder={needsKey ? undefined : "Leave empty to keep the current key"}
          description={
            server && needsKey && !apiKey ? "Enter the API key again, because the address changed" : undefined
          }
          value={apiKey}
          onChange={(event) => setApiKey(event.target.value)}
        />
        {key && <TestResult test={current} base={base!} retry={() => setAttempt(attempt + 1)} />}
      </div>

      <Input
        label="Name"
        required
        maxLength={80}
        placeholder="Home"
        value={name}
        onChange={(event) => setTypedName(event.target.value)}
      />

      {error && <FieldError>{error}</FieldError>}
      <Button
        type="submit"
        loading={saving}
        disabled={(needsKey || !!key) && !ready}
        className="w-full sm:w-auto sm:self-start sm:px-8"
      >
        {submitText}
      </Button>
      <LeaveGuard when={() => dirty && !saved.current} />
    </form>
  );
}

function Guide({ base }: { base: string | null }) {
  return (
    <div className="flex flex-col gap-6">
      <Task
        icon={mdiAccountPlusOutline}
        title="Create a user for syncing"
        link={base && `${base}/admin/users/new`}
        linkText="Create user"
      >
        A normal user without admin rights, for example named Sync.
      </Task>
      <Task
        icon={mdiShareVariantOutline}
        title="Share the albums with this user"
        link={base && `${base}/albums`}
        linkText="Open albums"
      >
        Choose the role Editor, so that photos can be added.
      </Task>
      <Task
        icon={mdiKeyVariant}
        title="Create an API key as this user"
        link={base && `${base}/user-settings?isOpen=api-keys`}
        linkText="Open API keys"
        extra={<CopyButton text={permissions.join("\n")} label="Copy list" />}
      >
        Sign in as the new user in a private window and select only these permissions for the key:
        <ul className="mt-2 flex flex-wrap gap-2">
          {permissions.map((permission) => (
            <Permission key={permission} name={permission} />
          ))}
        </ul>
      </Task>
    </div>
  );
}

type TaskProps = {
  icon: string;
  title: string;
  link: string | null;
  linkText: string;
  extra?: ReactNode;
  children: ReactNode;
};

function Task({ icon, title, link, linkText, extra, children }: TaskProps) {
  return (
    <section className="grid grid-cols-[2.75rem_1fr] gap-x-4">
      <span className="grid size-11 place-items-center rounded-xl bg-primary/10 text-primary">
        <Icon icon={icon} size="1.5rem" />
      </span>
      <div className="flex min-w-0 flex-col gap-3">
        <div>
          <h2 className="font-medium">{title}</h2>
          <div>{children}</div>
        </div>
        {(link || extra) && (
          <div className="flex flex-wrap gap-2">
            {link && (
              <ExternalLink href={link} className={externalButton({ variant: "tonal" })}>
                {linkText}
                <Icon icon={mdiOpenInNew} />
              </ExternalLink>
            )}
            {extra}
          </div>
        )}
      </div>
    </section>
  );
}

const Permission = ({ name }: { name: string }) => (
  <li className="rounded-lg bg-light-100 px-2.5 py-0.5 font-medium dark:bg-light-200">{name}</li>
);

function TestResult({ test, base, retry }: { test?: Test; base: string; retry: () => void }) {
  const missing = test?.result?.missing_permissions;
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (test) box.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [test]);

  return (
    <div ref={box} aria-live="polite" className="min-h-6 scroll-mb-28">
      {!test ? (
        <p className="flex gap-3">
          <Spinner className="text-primary" />
          Connecting
        </p>
      ) : test.error ? (
        <FieldError>{test.error}</FieldError>
      ) : missing?.length ? (
        <div className="flex flex-col gap-3">
          <p className="flex gap-2">
            <Icon icon={mdiAlertCircle} className={textColor.warning} />
            <span>
              Connected as <strong>{test.result!.user_name}</strong>, but the key needs more permissions. Edit it in
              Immich, add these and check again:
            </span>
          </p>
          <ul className="flex flex-wrap gap-2 ps-7.5">
            {missing.map((permission) => (
              <Permission key={permission} name={permission} />
            ))}
          </ul>
          <div className="flex flex-wrap gap-2 ps-7.5">
            <Button variant="tonal" onClick={retry}>
              Check again
            </Button>
            <ExternalLink
              href={`${base}/user-settings?isOpen=api-keys`}
              className={externalButton({ variant: "ghost" })}
            >
              Open API keys
              <Icon icon={mdiOpenInNew} />
            </ExternalLink>
          </div>
        </div>
      ) : (
        <p className="flex gap-2">
          <Icon icon={mdiCheckCircle} className={textColor.success} />
          <span className="min-w-0 wrap-anywhere">
            Connected as <strong>{test.result!.user_name}</strong> ({test.result!.user_email})
          </span>
        </p>
      )}
    </div>
  );
}
