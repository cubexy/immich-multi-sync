import { mdiCellphoneKey } from "@mdi/js";
import type { Totp } from "~/api/types";
import { externalButton } from "~/ui/Button";
import { Icon } from "~/ui/Icon";
import { CopyButton } from "./CopyButton";

// same entry as in the QR code
const issuer = "Immich Multi Sync";

export function TotpSetup({ secret, qr_svg }: Totp) {
  const link = `otpauth://totp/${encodeURIComponent(`${issuer}:admin`)}?secret=${secret}&issuer=${encodeURIComponent(issuer)}`;
  return (
    <div className="flex flex-col items-center gap-5">
      <p>
        Scan this with an authenticator app, for example the one in your password manager.
        <span className="pointer-fine:hidden"> If the app is on this phone, open it directly or paste the key.</span>
      </p>
      <img
        src={`data:image/svg+xml,${encodeURIComponent(qr_svg)}`}
        alt="QR code for the authenticator app"
        className="size-52 rounded-2xl border bg-white p-3"
      />
      <p className="text-center font-medium tracking-wider select-all">{secret.match(/.{1,4}/g)?.join(" ")}</p>
      <div className="flex flex-wrap justify-center gap-2">
        <CopyButton text={secret} label="Copy key" />
        <a href={link} className={externalButton({ variant: "tonal" }, "pointer-fine:hidden")}>
          <Icon icon={mdiCellphoneKey} />
          Open app
        </a>
      </div>
    </div>
  );
}
