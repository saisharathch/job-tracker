import postgres from 'postgres';
import {handle,REPORT_ROUTES} from './handler.mjs';

export default {
  async fetch(request,env){
    return handle(request,env,async(hash,route,allowed)=>{
      if(!env.PRIVATE_DB?.connectionString)throw Error('Missing binding');
      const sql=postgres(env.PRIVATE_DB.connectionString,{
        max:1,fetch_types:false,prepare:false,connect_timeout:4,idle_timeout:1
      });
      try{
        const rows=REPORT_ROUTES.has(route)
          ? await sql`select tracker_private.edge_report(${hash},${route},array(select jsonb_array_elements_text(${JSON.stringify(allowed)}::jsonb))) as result`
          : await sql`select tracker_private.edge_read(${hash},${route},array(select jsonb_array_elements_text(${JSON.stringify(allowed)}::jsonb))) as result`;
        return rows[0]?.result;
      }finally{
        await sql.end({timeout:1});
      }
    });
  }
};
