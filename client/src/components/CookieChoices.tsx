import { decide, useConsent } from "../consent";
import { Switch } from "./ui/Switch";

/** The switches behind the cookie banner, on the Cookie Policy page and the account page. */
export function CookieChoices() {
  const { maps, google } = useConsent();
  return (
    <div className="space-y-1">
      <Switch
        checked={maps}
        onChange={(on) => decide({ maps: on, google })}
        label="Maps"
        hint="Loads the map from OpenFreeMap (or Google Maps). They see your IP address and the area you look at."
      />
      <Switch
        checked={google}
        onChange={(on) => decide({ maps, google: on })}
        label="Google sign-in"
        hint="Loads Google's sign-in button. Google sees your IP address and may set cookies."
      />
    </div>
  );
}
