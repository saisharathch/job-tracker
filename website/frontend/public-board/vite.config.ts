import {defineConfig} from "vite";
import react from "@vitejs/plugin-react";
import {readFileSync,writeFileSync} from "node:fs";
import {resolve} from "node:path";
import {publicAuthConfig,authHeaders} from "./src/auth-config";

export default defineConfig(()=>{
  const config=publicAuthConfig(process.env);
  let outputHeaders:string;
  return {
    plugins:[react(),{name:"public-auth-headers",apply:"build",configResolved(resolved){
      const target=resolve(resolved.root,resolved.build.outDir,"_headers");
      outputHeaders=target;
    },closeBundle(){
      if(config)writeFileSync(outputHeaders,authHeaders(readFileSync(outputHeaders,"utf8"),config));
    }}],
    define:{__PUBLIC_AUTH_CONFIG__:JSON.stringify(config),__PUBLIC_CLOUD_ENABLED__:JSON.stringify(!!config?.cloudEnabled)},
    build:{outDir:"dist",emptyOutDir:true,rollupOptions:{output:{chunkFileNames:"assets/[name]-[hash].js"}}}
  };
});
