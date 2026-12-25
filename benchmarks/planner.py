import ast,base64,json,re,time
from pathlib import Path
import requests
from common import PROJECT,write,append,encode,MODEL_ID
import os


def credentials(path):
    """Accept a complete environment pair or a local file. Never mix providers."""
    key = os.environ.get("TOPOJEV_API_KEY")
    url = os.environ.get("TOPOJEV_BASE_URL")
    if key is None and url is None and path.is_file():
        text = path.read_text()
        token = re.search(r"sk-[A-Za-z0-9_-]+", text)
        endpoint = re.search(r'base_url\s*=\s*"([^"]+)"', text)
        key = token.group() if token else None
        url = endpoint.group(1) if endpoint else None
    if not (key and key.strip() and url and url.strip()) or key.strip() == "sk-EXAMPLE":
        raise ValueError("Set both TOPOJEV_API_KEY and TOPOJEV_BASE_URL or configure api.txt")
    return key.strip(), url.strip().rstrip("/")


source=ast.parse((PROJECT/'gpt_vln/planner.py').read_text())
CONSTANTS={n.targets[0].id:ast.literal_eval(n.value) for n in source.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ['INSTRUCTIONS','SCHEMA']}
SCHEMA=CONSTANTS['SCHEMA']
def image_content(path):return {'type':'input_image','image_url':'data:image/jpeg;base64,'+base64.b64encode(Path(path).read_bytes()).decode()}
class OperationalError(RuntimeError):pass
class ResponseFormatError(OperationalError):pass
MAX_FORMAT_ATTEMPTS = 3

def parse_response_json(data, validator):
 """Select one final message; concatenate text parts only within that message."""
 output=data.get('output')
 if not isinstance(output,list):raise ResponseFormatError('Missing response output list')
 messages=[item for item in output if isinstance(item,dict)
           and item.get('type','message')=='message'
           and item.get('role','assistant')=='assistant']
 finals=[item for item in messages if item.get('phase')=='final_answer']
 selected=finals or [item for item in messages if item.get('phase') is None]
 if not selected:raise ResponseFormatError('No final or unphased assistant message')
 decisions=[]
 for item in selected:
  content=item.get('content')
  if not isinstance(content,list):raise ResponseFormatError('Invalid message content')
  parts=[part.get('text') for part in content if isinstance(part,dict) and part.get('type')=='output_text']
  if not parts or any(not isinstance(part,str) for part in parts):raise ResponseFormatError('Missing message output text')
  try:
   decision=json.loads(''.join(parts))
   validator(decision)
  except (ValueError,TypeError,KeyError,OperationalError) as exc:
   raise ResponseFormatError('Invalid final JSON: '+str(exc))
  decisions.append(decision)
 if any(decision!=decisions[0] for decision in decisions[1:]):
  raise ResponseFormatError('Conflicting final JSON messages')
 return decisions[0], {'selected_phase':'final_answer' if finals else 'unphased',
     'selected_messages':len(selected),'duplicate_messages':len(selected)-1,
     'ignored_messages':len(messages)-len(selected)}
class Planner:
 def __init__(self,benchmark,output):
  self.key, self.base = credentials(PROJECT / 'api.txt')
  self.session=requests.Session();self.output=Path(output);self.seq=0
  self.instructions=CONSTANTS['INSTRUCTIONS']
  if benchmark=='ovon':self.instructions+='\nThis is open-vocabulary object-goal navigation. Find any valid instance of the requested category by visual exploration. No route instruction is supplied. Stop only after approaching the target closely. Never infer that a category is absent merely because it is not currently visible.'
  elif benchmark=='hm3d_v2':self.instructions+='\nThis is object-goal navigation. Find any valid instance of the requested category by visual exploration. No route instruction is supplied. Stop only after approaching the target closely. Never infer that a category is absent merely because it is not currently visible.'
  elif benchmark in ('r2r','rxr'):pass
  else:self.instructions=self.instructions.replace('before ending the episode','before declaring the current navigation stage complete');self.instructions+='\nThis is one long-horizon task containing multiple ordered navigation stages. Infer the stage order from the full instruction. A stop action marks completion of exactly ONE navigation stage and then continues to the next stage; do not combine multiple stages into one stop. Grab/release are symbolic task context, not physical arm actions. Use the number of previous stop declarations and your visual memory to track progress. The environment does not tell you whether a stop was correct. Preserve memory between stages.'
  self.usage={'requests':0,'input_tokens':0,'output_tokens':0,'total_tokens':0,'cached_input_tokens':0,'reasoning_tokens':0,'failed_requests':0,'requests_without_usage':0,'api_seconds':0.}
 def validate_decision(self,decision):
  if not isinstance(decision,dict) or set(decision)!=set(['action','node_id']) or decision['action'] not in ['move','stop','inspect'] or not isinstance(decision['node_id'],str):raise OperationalError('Invalid action schema')
 def decide(self,step,messages):
  payload={'model':MODEL_ID,'instructions':self.instructions,'input':messages,'max_output_tokens':2048,'text':{'format':{'type':'json_schema','name':'navigation_action','strict':True,'schema':getattr(self,'schema',SCHEMA)}}}
  return self._request_json(step,payload,self.validate_decision,'navigation')
 def _request_json(self,step,payload,validator,request_kind):
  failures=0;format_failures=0
  while True:
   before=dict(self.usage)
   self.seq+=1;self.usage['requests']+=1;start=time.monotonic();record={'step':step,'request_index':self.seq,'started_unix':time.time(),'model_requested':MODEL_ID,'request_kind':request_kind}
   if request_kind=='navigation' and getattr(self, 'skill_manifest', None):
    record['skill_prompt_sha256']=self.skill_manifest['prompt_sha256'];record['skill_rule_count']=self.skill_manifest['rule_count']
   if request_kind=='navigation' and getattr(self, 'task_representation', None) is not None:
    record['skill_active_rule_ids']=[x['id'] for x in (self.task_representation.last_context or {}).get('bound_constraints',[])]
   append(self.output/'request_journal.jsonl',record);retry=False;retry_delay=None
   try:
    response=self.session.post(self.base+'/responses',headers={'Authorization':'Bearer '+self.key},json=payload,timeout=(15,180));record['http_status']=response.status_code
    try:data=response.json()
    except ValueError:
     if response.ok:raise ResponseFormatError('HTTP response body is not JSON')
     data={}
    if not response.ok:
     record['provider_error']=data.get('error') if isinstance(data,dict) else None;retry=response.status_code in [408,425,429] or response.status_code>=500
     raise OperationalError('HTTP '+str(response.status_code))
    if not isinstance(data,dict):raise ResponseFormatError('HTTP response JSON must be an object')
    record['response']=data;u=data.get('usage') or {}
    for k in ['input_tokens','output_tokens','total_tokens']:self.usage[k]+=u.get(k,0)
    self.usage['cached_input_tokens']+=u.get('input_tokens_details',{}).get('cached_tokens',0);self.usage['reasoning_tokens']+=u.get('output_tokens_details',{}).get('reasoning_tokens',0)
    if not u:self.usage['requests_without_usage']+=1
    if data.get('model')!=MODEL_ID:raise OperationalError('Model routing mismatch')
    if data.get('status')!='completed':raise ResponseFormatError('Incomplete API response')
    decision,record['response_parsing']=parse_response_json(data,validator)
    return decision
   except (requests.RequestException,OperationalError,ValueError) as e:
    record['error']=str(e).replace(self.key,'[REDACTED]');self.usage['failed_requests']+=1
    if 'response' not in record:self.usage['requests_without_usage']+=1
    if isinstance(e,requests.RequestException):retry=True
    if isinstance(e,ResponseFormatError):
     format_failures+=1;retry=format_failures<MAX_FORMAT_ATTEMPTS;retry_delay=2**(format_failures-1)
     record.update(error_kind='response_format',format_failure_count=format_failures,will_retry=retry)
    if not retry:raise OperationalError(record['error'])
    failures+=1
   finally:
    record['elapsed_seconds']=time.monotonic()-start;self.usage['api_seconds']+=record['elapsed_seconds'];write(self.output/'api'/('%05d.json'%self.seq),record);write(self.output/'usage.json',self.usage)
    if not hasattr(self,'usage_by_kind'):self.usage_by_kind={}
    subtotal=self.usage_by_kind.setdefault(request_kind,{k:0 for k in self.usage})
    for k in self.usage:subtotal[k]+=self.usage[k]-before[k]
    write(self.output/'usage_by_kind.json',self.usage_by_kind)
   delay=retry_delay if retry_delay is not None else min(300,30*failures)
   wait_file='response_format_wait.json' if retry_delay is not None else 'network_wait.json'
   write(self.output/wait_file,{'step':step,'failures':format_failures if retry_delay is not None else failures,'retry_seconds':delay});time.sleep(delay)


class FeaturePlanner(Planner):
    '''Apply the selected instruction and movement settings to the navigation policy.'''

    def __init__(self, benchmark, output, config):
        super().__init__(benchmark, output)
        self.skill_manifest = None
        self.task_representation = None
        if config.get('skill_mode', 'off') == 'full':
            if benchmark not in ('r2r', 'rxr'):
                raise ValueError('Skill ablation requires VLN')
            from skill_guidance import bundle
            prompt, self.skill_manifest = bundle(Path(__file__).resolve().parent.parent/'skills/vln-instruction-guidance')
            self.instructions += prompt
            write(self.output/'skill_manifest.json', self.skill_manifest)
            (self.output/'skill_prompt.txt').write_text(prompt)
        if config.get('skill_mode', 'off') == 'structured':
            if benchmark not in ('r2r', 'rxr'):
                raise ValueError('Structured skill requires VLN')
            from task_representation import TASK_SCHEMA
            if config.get('skill_version') == '2.1':
                from skill21 import TaskRepresentation, PROMPT, manifest
            else:
                from task_representation import TaskRepresentation, PROMPT, manifest
            self.task_representation = TaskRepresentation(self.output)
            self.schema = TASK_SCHEMA
            self.instructions += PROMPT
            self.skill_manifest = manifest()
            write(self.output/'skill_manifest.json', self.skill_manifest)
            (self.output/'skill_prompt.txt').write_text(PROMPT)
        if config['movement_validation']:
            self.instructions += ('\nMovement receipts report measured execution, not task success. '
                                  'A blocked/partial route was aborted; use the new observation to reconsider. '
                                  'Suppressed move IDs are temporarily illegal from this approach.')
            if config.get('mv_version') == '2.0':
                from movement_v2 import PROMPT as movement_prompt
                self.instructions += movement_prompt

    def validate_decision(self, decision):
        if self.task_representation is not None:
            if not isinstance(decision, dict) or set(decision) != {'action', 'node_id', 'task_state'}:
                raise OperationalError('Invalid task-state action schema')
            return Planner.validate_decision(self, {key: decision[key] for key in ('action', 'node_id')})
        return super().validate_decision(decision)

    def close(self):
        self.session.close()
