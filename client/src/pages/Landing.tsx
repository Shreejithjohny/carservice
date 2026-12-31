import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowRight, CarFront, KeyRound, MapPin, Navigation, Video } from "lucide-react";
import { Logo } from "../components/Logo";
import { SiteFooter } from "../components/SiteFooter";
import { Magnetic } from "../components/ui/Magnetic";

export function Landing() {
  return (
    <div className="min-h-dvh bg-ink text-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <Logo size={34} className="text-xl" onDark />
        <div className="flex gap-2">
          <Link to="/login/driver" className="hidden rounded-full px-4 py-2 text-sm text-white/70 sm:inline-block">Staff sign in</Link>
          <Link to="/login" className="rounded-full px-4 py-2 text-sm text-white/80">Sign in</Link>
          <Link to="/register" className="rounded-full bg-brand px-4 py-2 text-sm font-semibold">Create account</Link>
        </div>
      </header>
      <main id="main">
      <section className="mx-auto grid max-w-6xl items-center gap-10 px-6 py-16 md:grid-cols-2">
        <div>
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-2 text-xs text-white/70"><MapPin size={14} className="text-sky-400" /> Service that comes to you</div>
            <h1 className="mt-3 text-5xl font-extrabold leading-[1.05] md:text-6xl">Car care, delivered to your doorstep.</h1>
          <p className="mt-4 max-w-md text-white/70">
            We collect your car, service it and bring it back. Follow our driver on a map, and approve extra repairs before we do them.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Magnetic>
              <Link to="/register" className="inline-flex items-center gap-2 rounded-full bg-brand px-5 py-3 font-semibold">
                Book a service <ArrowRight size={16} />
              </Link>
            </Magnetic>
            <Link to="/login" className="rounded-full border border-white/15 px-5 py-3">Sign in</Link>
          </div>
        </div>
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          className="rounded-[32px] border border-white/10 bg-white/5 p-6 backdrop-blur-xl"
        >
          <div className="flex items-center gap-3 text-sky-400"><CarFront size={18} /> How it works</div>
          <h2 className="mt-3 text-2xl font-bold">You see every step, and every price.</h2>
          <p className="mt-2 text-sm text-white/70">The total with GST is shown before you book. Extra work needs your approval first.</p>
          <div className="mt-6 grid grid-cols-3 gap-2 text-center text-xs">
            <div className="rounded-2xl bg-white/10 p-3"><Navigation size={16} className="mx-auto mb-1" /> Driver on a map</div>
            <div className="rounded-2xl bg-white/10 p-3"><KeyRound size={16} className="mx-auto mb-1" /> Handover by code</div>
            <div className="rounded-2xl bg-white/10 p-3"><Video size={16} className="mx-auto mb-1" /> Repair photos</div>
          </div>
        </motion.div>
      </section>
      </main>
      <SiteFooter className="px-4 pb-8 text-white/70" />
    </div>
  );
}
