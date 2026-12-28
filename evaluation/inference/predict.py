from gst_reader import *



TARGET=('Transcribe the single printed number in this small image. Copy all digits, '
            'grouping commas, decimal point and any sign exactly. Ignore currency symbols. '
            'Do not infer missing digits or calculate. Return only the number as plain text, '
            'or null if uncertain, clipped, or more than one number is visible.')

def load():
    import torch, transformers, PIL
    from PIL import Image
    from transformers import AutoModelForImageTextToText,AutoProcessor
    args=dict(token=os.environ['HF_TOKEN'],revision=MODEL_SHA,trust_remote_code=True)
    print('Loading BF16 Patram on',torch.cuda.get_device_name(0),flush=True)
    processor=AutoProcessor.from_pretrained(MODEL,use_fast=False,**args)
    model=AutoModelForImageTextToText.from_pretrained(MODEL,dtype=torch.bfloat16,device_map='cuda:0',**args).eval()
    @torch.inference_mode()
    def ask(blob,name):
        im=Image.open(io.BytesIO(blob)).convert('RGB')
        im.thumbnail((1240,1520) if not name.startswith("Check this") else (1536,1664))
        msgs=[{'role':'user','content':[{'type':'image'},{'type':'text','text':name}]}]
        prompt=processor.tokenizer.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True)
        torch.cuda.synchronize()
        start=time.perf_counter()
        batch=processor(text=prompt,images=[im],return_tensors='pt')
        inputs={k:(v.to('cuda:0',dtype=torch.bfloat16) if torch.is_tensor(v) and v.is_floating_point()
                    else v.to('cuda:0') if torch.is_tensor(v) else v) for k,v in batch.items()}
        out=model.generate(**inputs,do_sample=False,max_new_tokens=24 if name==TARGET else 96 if name==HEADER else 680)
        ids=out[:,inputs['input_ids'].shape[1]:]
        decoded=processor.post_process_image_text_to_text(ids) if hasattr(processor,'post_process_image_text_to_text') else processor.tokenizer.batch_decode(ids,skip_special_tokens=True)
        raw=decoded[0] if isinstance(decoded,(list,tuple)) else decoded
        torch.cuda.synchronize()
        return dict(raw=str(raw),seconds=time.perf_counter()-start)


    return ask

