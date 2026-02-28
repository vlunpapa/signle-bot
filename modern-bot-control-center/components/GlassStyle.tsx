
import React from 'react';
import { BotState, InternalModule } from '../types';

interface Props {
  mainBot: BotState;
  relayBot: BotState;
  modules: InternalModule[];
  onGlobalAction: (action: 'start' | 'stop' | 'restart') => void;
}

const GlassStyle: React.FC<Props> = ({ mainBot, relayBot, modules, onGlobalAction }) => {
  return (
    <div className="relative animate-in zoom-in-95 duration-500">
      {/* Decorative Blobs */}
      <div className="absolute -top-20 -left-20 w-64 h-64 bg-purple-300 rounded-full mix-blend-multiply filter blur-3xl opacity-30 animate-pulse"></div>
      <div className="absolute -bottom-20 -right-20 w-64 h-64 bg-blue-300 rounded-full mix-blend-multiply filter blur-3xl opacity-30 animate-pulse delay-700"></div>

      <div className="relative backdrop-blur-2xl bg-white/40 border border-white/50 shadow-[0_8px_32px_0_rgba(31,38,135,0.15)] rounded-[3rem] p-8 md:p-12">
        <header className="flex flex-col md:flex-row md:items-center justify-between gap-6 mb-12">
          <div>
            <h1 className="text-4xl font-black text-slate-900 tracking-tight">Signal <span className="text-transparent bg-clip-text bg-gradient-to-r from-blue-600 to-indigo-600">Console</span></h1>
            <p className="text-slate-600 font-medium opacity-80 mt-1">Intelligent automation dashboard</p>
          </div>
          <div className="flex p-1.5 bg-white/40 backdrop-blur-md rounded-2xl border border-white/60">
            <button onClick={() => onGlobalAction('start')} className="px-5 py-2 rounded-xl bg-emerald-500 text-white font-bold text-sm shadow-lg hover:brightness-110 transition-all">Launch All</button>
            <button onClick={() => onGlobalAction('stop')} className="px-5 py-2 rounded-xl text-rose-600 font-bold text-sm hover:bg-rose-50 transition-all">Kill All</button>
          </div>
        </header>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {[mainBot, relayBot].map((bot, i) => (
            <div key={i} className="bg-white/60 backdrop-blur-lg border border-white/80 rounded-3xl p-6 shadow-sm hover:translate-y-[-4px] transition-all">
              <div className="flex items-center gap-4 mb-6">
                <div className={`w-3 h-3 rounded-full ${bot.status === 'running' ? 'bg-emerald-500 animate-pulse' : 'bg-slate-300'}`}></div>
                <h2 className="text-xl font-bold text-slate-800">{bot.name}</h2>
                <span className="ml-auto font-mono text-[10px] bg-slate-100 px-2 py-1 rounded text-slate-500">{bot.filename}</span>
              </div>
              <div className="flex flex-wrap gap-2">
                {['Start', 'Pause', 'Restart', 'Terminate'].map(action => (
                   <button key={action} className={`px-4 py-2 rounded-xl text-xs font-bold transition-all ${
                     action === 'Terminate' ? 'bg-rose-50 text-rose-600 hover:bg-rose-100' : 'bg-slate-900/5 text-slate-700 hover:bg-slate-900/10'
                   }`}>
                     {action}
                   </button>
                ))}
              </div>
            </div>
          ))}

          <div className="lg:col-span-2 mt-4">
             <div className="bg-gradient-to-br from-indigo-600 to-blue-700 rounded-[2.5rem] p-8 text-white shadow-2xl">
                <h3 className="text-lg font-bold mb-6 flex items-center gap-2">
                  <span className="w-2 h-2 bg-emerald-400 rounded-full"></span>
                  Logic Core Systems
                </h3>
                <div className="space-y-6">
                  {modules.map((m, i) => (
                    <div key={i} className="flex flex-col md:flex-row md:items-center justify-between gap-4 p-4 rounded-2xl bg-white/10 border border-white/10">
                      <div>
                        <p className="text-indigo-200 text-[10px] font-black uppercase tracking-widest">{m.subType}</p>
                        <h4 className="text-lg font-bold">{m.name}</h4>
                        <p className="text-emerald-300 text-xs font-mono flex items-center gap-2 mt-1">
                          <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-300"></span>
                          {m.status}
                        </p>
                      </div>
                      <div className="md:text-right">
                        <p className="text-[10px] text-white/40 uppercase font-bold tracking-widest mb-1">Telemetry Status</p>
                        <p className="text-xs text-white/70 font-mono italic max-w-xs">{m.lastRecord}</p>
                      </div>
                    </div>
                  ))}
                </div>
             </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default GlassStyle;
