"""ctypes field layout for the pinned sherpa-onnx 2.0.3 C ABI (Xiaomi, Apache-2.0)."""
import ctypes as C

class FeatureConfig(C.Structure):
    _fields_=[
        ('sample_rate',C.c_int32),
        ('feature_dim',C.c_int32),
    ]

class OfflineTransducerModelConfig(C.Structure):
    _fields_=[
        ('encoder',C.c_char_p),
        ('decoder',C.c_char_p),
        ('joiner',C.c_char_p),
    ]

class OfflineParaformerModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineNemoEncDecCtcModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineWhisperModelConfig(C.Structure):
    _fields_=[
        ('encoder',C.c_char_p),
        ('decoder',C.c_char_p),
        ('language',C.c_char_p),
        ('task',C.c_char_p),
        ('tail_paddings',C.c_int32),
        ('enable_token_timestamps',C.c_int32),
        ('enable_segment_timestamps',C.c_int32),
    ]

class OfflineTdnnModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineSenseVoiceModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
        ('language',C.c_char_p),
        ('use_itn',C.c_int32),
    ]

class OfflineMoonshineModelConfig(C.Structure):
    _fields_=[
        ('preprocessor',C.c_char_p),
        ('encoder',C.c_char_p),
        ('uncached_decoder',C.c_char_p),
        ('cached_decoder',C.c_char_p),
        ('merged_decoder',C.c_char_p),
    ]

class OfflineFireRedAsrModelConfig(C.Structure):
    _fields_=[
        ('encoder',C.c_char_p),
        ('decoder',C.c_char_p),
    ]

class OfflineDolphinModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineZipformerCtcModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineCanaryModelConfig(C.Structure):
    _fields_=[
        ('encoder',C.c_char_p),
        ('decoder',C.c_char_p),
        ('src_lang',C.c_char_p),
        ('tgt_lang',C.c_char_p),
        ('use_pnc',C.c_int32),
    ]

class OfflineWenetCtcModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineOmnilingualAsrCtcModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineMedAsrCtcModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineFunASRNanoModelConfig(C.Structure):
    _fields_=[
        ('encoder_adaptor',C.c_char_p),
        ('llm',C.c_char_p),
        ('embedding',C.c_char_p),
        ('tokenizer',C.c_char_p),
        ('system_prompt',C.c_char_p),
        ('user_prompt',C.c_char_p),
        ('max_new_tokens',C.c_int32),
        ('temperature',C.c_float),
        ('top_p',C.c_float),
        ('seed',C.c_int32),
        ('language',C.c_char_p),
        ('itn',C.c_int32),
        ('hotwords',C.c_char_p),
    ]

class OfflineFireRedAsrCtcModelConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
    ]

class OfflineQwen3ASRModelConfig(C.Structure):
    _fields_=[
        ('conv_frontend',C.c_char_p),
        ('encoder',C.c_char_p),
        ('decoder',C.c_char_p),
        ('tokenizer',C.c_char_p),
        ('max_total_len',C.c_int32),
        ('max_new_tokens',C.c_int32),
        ('temperature',C.c_float),
        ('top_p',C.c_float),
        ('seed',C.c_int32),
        ('hotwords',C.c_char_p),
    ]

class OfflineCohereTranscribeModelConfig(C.Structure):
    _fields_=[
        ('encoder',C.c_char_p),
        ('decoder',C.c_char_p),
        ('language',C.c_char_p),
        ('use_punct',C.c_int32),
        ('use_itn',C.c_int32),
    ]

class OfflineModelConfig(C.Structure):
    _fields_=[
        ('transducer',OfflineTransducerModelConfig),
        ('paraformer',OfflineParaformerModelConfig),
        ('nemo_ctc',OfflineNemoEncDecCtcModelConfig),
        ('whisper',OfflineWhisperModelConfig),
        ('tdnn',OfflineTdnnModelConfig),
        ('tokens',C.c_char_p),
        ('num_threads',C.c_int32),
        ('debug',C.c_int32),
        ('provider',C.c_char_p),
        ('model_type',C.c_char_p),
        ('modeling_unit',C.c_char_p),
        ('bpe_vocab',C.c_char_p),
        ('telespeech_ctc',C.c_char_p),
        ('sense_voice',OfflineSenseVoiceModelConfig),
        ('moonshine',OfflineMoonshineModelConfig),
        ('fire_red_asr',OfflineFireRedAsrModelConfig),
        ('dolphin',OfflineDolphinModelConfig),
        ('zipformer_ctc',OfflineZipformerCtcModelConfig),
        ('canary',OfflineCanaryModelConfig),
        ('wenet_ctc',OfflineWenetCtcModelConfig),
        ('omnilingual',OfflineOmnilingualAsrCtcModelConfig),
        ('medasr',OfflineMedAsrCtcModelConfig),
        ('funasr_nano',OfflineFunASRNanoModelConfig),
        ('fire_red_asr_ctc',OfflineFireRedAsrCtcModelConfig),
        ('qwen3_asr',OfflineQwen3ASRModelConfig),
        ('cohere_transcribe',OfflineCohereTranscribeModelConfig),
    ]

class OfflineLMConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
        ('scale',C.c_float),
    ]

class HomophoneReplacerConfig(C.Structure):
    _fields_=[
        ('dict_dir',C.c_char_p),
        ('lexicon',C.c_char_p),
        ('rule_fsts',C.c_char_p),
    ]

class OfflineCtcFstDecoderConfig(C.Structure):
    _fields_=[
        ('graph',C.c_char_p),
        ('max_active',C.c_int32),
    ]

class OfflineRecognizerConfig(C.Structure):
    _fields_=[
        ('feat_config',FeatureConfig),
        ('model_config',OfflineModelConfig),
        ('lm_config',OfflineLMConfig),
        ('decoding_method',C.c_char_p),
        ('max_active_paths',C.c_int32),
        ('hotwords_file',C.c_char_p),
        ('hotwords_score',C.c_float),
        ('rule_fsts',C.c_char_p),
        ('rule_fars',C.c_char_p),
        ('blank_penalty',C.c_float),
        ('hr',HomophoneReplacerConfig),
        ('ctc_fst_decoder_config',OfflineCtcFstDecoderConfig),
    ]

class SpeakerEmbeddingExtractorConfig(C.Structure):
    _fields_=[
        ('model',C.c_char_p),
        ('num_threads',C.c_int32),
        ('debug',C.c_int32),
        ('provider',C.c_char_p),
    ]
