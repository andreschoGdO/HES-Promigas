PVObject_=pvModule
  Version=8.0
  Flags=$00908243

  PVObject_Commercial=pvCommercial
    Comment=www.trinasolar.com  (China)
    Flags=$0041
    Manufacturer=Trina Solar
    Model=TSM-740NEG21C.20Q
    DataSource=TSL 2026 01
    YearBeg=2025
    Width=1.303
    Height=2.384
    Depth=0.033
    Weight=38.300
    NPieces=100
    PriceDate=24/04/19 10:39
    Currency=EUR
    Remarks, Count=2
      Str_1
      Str_2
    End of Remarks
  End of PVObject pvCommercial

  Technol=mtSiMono
  NCelS=66
  NCelP=4
  NDiode=3
  GRef=1000
  TRef=25.0
  PNom=740.0
  PNomTolLow=0.00
  PNomTolUp=3.00
  BifacialityFactor=0.850
  Isc=18.540
  Voc=50.10
  Imp=17.580
  Vmp=42.10
  muISC=7.36
  muVocSpec=-120.3
  muPmpReq=-0.260
  RShunt=400
  Rp_0=50000
  Rp_Exp=5.50
  RSerie=0.137
  Gamma=1.074
  muGamma=-0.0002
  VMaxIEC=1500
  VMaxUL=1500
  Absorb=0.90
  ARev=3.200
  BRev=12.156
  RDiode=0.010
  VRevDiode=-0.70
  AirMassRef=1.500
  CellWidth=0.210
  CellHeight=0.053
  SandiaAMCorr=50.000

  PVObject_IAM=pvIAM
    Flags=$00
    IAMMode=UserProfile
    IAMProfile=TCubicProfile
      NPtsMax=9
      NPtsEff=9
      LastCompile=$008D
      Mode=3
      Point_1=0.0,1.00000
      Point_2=30.0,1.00000
      Point_3=50.0,1.00000
      Point_4=60.0,0.99800
      Point_5=70.0,0.99000
      Point_6=75.0,0.97500
      Point_7=80.0,0.93200
      Point_8=85.0,0.74900
      Point_9=90.0,0.00000
    End of TCubicProfile
  End of PVObject pvIAM
End of PVObject pvModule
